"""Reconcile one confirmed bracket exit with the risk ledger, then release exposure."""

import datetime as dt
import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal, ROUND_FLOOR
from typing import NamedTuple


class Evidence(NamedTuple):
    execution_id: str
    fx_rate: object
    fees_eur_minor: int
    position_qty: str
    observed_at: dt.datetime


def mark_minor(state, bid, quote_at, now, fx_rate, sizing):
    if (not dt.timedelta(0) <= now - quote_at <= dt.timedelta(seconds=5)
            or not state.average_fill_price or state.bracket_status == "CLOSED"):
        raise ValueError("open position and current bid required")
    quantity = Decimal(state.filled_quantity) - sum(
        Decimal(leg.filled_quantity) for leg in state.bracket_legs)
    price = Decimal(bid)
    if not price.is_finite() or price <= 0 or quantity <= 0:
        raise ValueError("invalid mark")
    fx = sizing._validate_fx(fx_rate, now)
    return int(((price - Decimal(state.average_fill_price)) * quantity * fx * 100)
               .to_integral_value(rounding=ROUND_FLOOR))


def settle(runtime, modules, intent_id, evidence, now):
    ledger, oms = modules["risk_ledger"], modules["oms"]
    state = oms.get_state(runtime.oms, intent_id)
    exits = [leg for leg in state.bracket_legs if Decimal(leg.filled_quantity)]
    if not exits:
        raise ValueError("bracket exit required")
    rec = state.intent.recommendation_hash
    ledger.verify(runtime.risk)
    prior = runtime.risk.execute(
        "SELECT entity_id,payload_json FROM paper_risk_events WHERE event_type='SETTLEMENT' "
        "AND json_extract(payload_json,'$.recommendation_hash')=?", (rec,)).fetchone()
    if prior and evidence is None:
        if json.loads(prior[1])["details"]["intent"] != state.intent.intent_hash:
            raise ValueError("settlement conflict")
        modules["reservations"].release(runtime.reservations, state.intent.reservation_id,
                                        closed_intent=state.intent, runtime=runtime, modules=modules)
        return "ALREADY_SETTLED"
    if not prior:
        ledger._append(runtime.risk, "SETTLEMENT_PENDING", rec, now,
                       {"recommendation_hash": rec, "execution_id": None})
    result = _bracket_result(runtime.oms, state, evidence, now, modules["sizing"], ledger._new_york_date)
    if result is None:
        if prior:
            raise ValueError("settlement conflict")
        return "PENDING"
    parts, last_at, pnl, details = result
    if prior:
        if prior[0] != parts[-1].execution_id or json.loads(prior[1])["details"] != details:
            raise ValueError("settlement conflict")
    else:
        ledger.record_settlement(
            runtime.risk, rec, ledger._new_york_date(last_at).isoformat(),
            int(pnl.to_integral_value(rounding=ROUND_FLOOR)), last_at,
            execution_id=parts[-1].execution_id, details=details)
    modules["reservations"].release(runtime.reservations, state.intent.reservation_id,
                                    closed_intent=state.intent, runtime=runtime, modules=modules)
    return "ALREADY_SETTLED" if prior else "SETTLED"


def settle_shadow_close(db, oms, intent_id, evidence, sizing, now):
    """Account for simulated flat-by fills only. Never mutate paper risk or reservations."""
    with _atomic(db):
        return _settle_shadow_close(db, oms, intent_id, evidence, sizing, now)


@contextmanager
def _atomic(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except Exception:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def _settle_shadow_close(db, oms, intent_id, evidence, sizing, now):
    db.execute("""CREATE TABLE IF NOT EXISTS shadow_settlements(
        execution_id TEXT PRIMARY KEY, intent_id TEXT UNIQUE NOT NULL,
        evidence_json TEXT NOT NULL, net_eur_minor INTEGER NOT NULL)""")
    state = oms.get_state(db, intent_id)
    rows = dict(db.execute(
        "SELECT action_key,payload FROM shadow_actions WHERE intent_id=? "
        "AND action_key IN ('exit','confirmed','overdue')", (intent_id,)))
    if (set(rows) != {"exit", "confirmed"} or state.status.value != "FILLED"
            or Decimal(state.filled_quantity) != 1 or len(state.bracket_legs) != 2
            or any(Decimal(leg.filled_quantity) or leg.broker_status not in
                   {"expired", "canceled", "rejected"} for leg in state.bracket_legs)):
        raise ValueError("unresolved or competing shadow exit")
    order, fill = json.loads(rows["exit"]), json.loads(rows["confirmed"])
    at = dt.datetime.fromisoformat(fill["observed_at"])
    price = Decimal(fill["exit_fill_price"])
    if (not isinstance(evidence, Evidence) or not evidence.execution_id
            or evidence.execution_id != fill["exit_execution_id"]
            or fill["exit_client_id"] != order["client_order_id"]
            or fill["symbol"] != state.intent.symbol or order["symbol"] != state.intent.symbol
            or fill.get("exit_fill_qty") != "1" or order["qty"] != "1" or order["side"] != "sell"
            or not price.is_finite() or price < Decimal(order["limit_price"])
            or Decimal(fill["position"]) != 0 or fill["other_open_orders"] != 0
            or type(evidence.fees_eur_minor) is not int or evidence.fees_eur_minor < 0
            or Decimal(evidence.position_qty) != 0 or not at <= evidence.observed_at <= now
            or now - evidence.observed_at > dt.timedelta(seconds=5)):
        raise ValueError("invalid shadow settlement evidence")
    fx = sizing._validate_fx(evidence.fx_rate, at)
    net = int(((price - Decimal(state.average_fill_price)) * fx * 100).to_integral_value(
        rounding=ROUND_FLOOR)) - evidence.fees_eur_minor
    detail = json.dumps({"intent": state.intent.intent_hash, "order": order, "fill": fill,
                         "entry": state.average_fill_price, "fees": evidence.fees_eur_minor,
                         "fx": str(fx), "fx_hash": evidence.fx_rate.source_hash}, sort_keys=True)
    record = (evidence.execution_id, intent_id, detail, net)
    existing = db.execute("SELECT * FROM shadow_settlements WHERE execution_id=? OR intent_id=?",
                          record[:2]).fetchall()
    if existing and existing != [record]:
        raise ValueError("conflicting simulated settlement")
    if not existing:
        _unique_executions(db, [evidence.execution_id])
        db.execute("INSERT INTO shadow_settlements VALUES(?,?,?,?)", record)
    return net


def _bracket_result(db, state, evidence, now, sizing, new_york_date):
    intent_id = state.intent.intent_id
    exits = [leg for leg in state.bracket_legs if Decimal(leg.filled_quantity)]
    parts = (evidence,) if isinstance(evidence, Evidence) else evidence
    if (state.bracket_status != "CLOSED" or not isinstance(parts, (tuple, list)) or not parts or len(exits) != 1
            or Decimal(state.filled_quantity) != 1 or not state.average_fill_price
            or Decimal(exits[0].filled_quantity) != 1 or exits[0].broker_status != "filled"
            or not exits[0].average_fill_price
            or not all(isinstance(part, Evidence) for part in parts)
            or exits[0].execution_ids != tuple(part.execution_id for part in parts)
            or any(Decimal(part.position_qty) != 0
                   or type(part.fees_eur_minor) is not int or part.fees_eur_minor < 0
                   or not dt.timedelta(0) <= now - part.observed_at <= dt.timedelta(seconds=5)
                   for part in parts)):
        return None
    events = db.execute(
        "SELECT recorded_at,payload_json FROM paper_oms_events WHERE intent_id=? "
        "AND event_type='LEG_FILL' ORDER BY sequence", (intent_id,)).fetchall()
    if len(events) != len(parts):
        raise ValueError("exit execution count mismatch")
    entry = Decimal(state.average_fill_price)
    quantity = notional = pnl = Decimal(0)
    fills = []
    last_at = None
    for (timestamp, raw), part in zip(events, parts):
        at = dt.datetime.fromisoformat(timestamp)
        payload = json.loads(raw)
        qty, price = Decimal(payload["quantity"]), Decimal(payload["price"])
        if (payload["execution_id"] != part.execution_id or payload["role"] != exits[0].role
                or at > part.observed_at or qty <= 0 or price <= 0
                or (last_at is not None and (at < last_at or
                    new_york_date(at) != new_york_date(last_at)))):
            raise ValueError("inconsistent exit evidence")
        last_at = at
        fx = sizing._validate_fx(part.fx_rate, at)
        quantity += qty
        notional += price * qty
        pnl += (price - entry) * qty * fx * 100 - part.fees_eur_minor
        fills.append({"execution_id": part.execution_id, "quantity": str(qty),
                      "price": str(price), "at": timestamp, "fx": str(fx),
                      "fx_hash": part.fx_rate.source_hash, "fees_eur_minor": part.fees_eur_minor})
    if quantity != 1 or notional != Decimal(exits[0].average_fill_price):
        raise ValueError("exit quantity or weighted average mismatch")
    details = {"intent": state.intent.intent_hash, "entry": str(entry), "exit": str(notional),
               "fees_eur_minor": sum(part.fees_eur_minor for part in parts), "fills": fills}
    return parts, last_at, pnl, details


class ShadowAccounting:
    """Read cached FX and execution evidence, with no broker or risk ledger handle."""

    def __init__(self, sizing, ledger, rates, proofs):
        self.sizing, self.ledger = sizing, ledger
        self.rates, self.proofs = rates, proofs

    def observe(self, db, oms, key, action, obs, now):
        try:
            with _atomic(db):
                return self._observe(db, oms, key, action, obs, now)
        except sqlite3.IntegrityError as exc:
            raise ValueError("conflicting simulated execution") from exc

    def _observe(self, db, oms, key, action, obs, now):
        state = oms.get_state(db, key)
        db.execute("""CREATE TABLE IF NOT EXISTS shadow_marks(
            intent_id TEXT PRIMARY KEY, checked_at TEXT NOT NULL, quote_at TEXT,
            unrealized_eur_minor INTEGER, fx_hash TEXT, status TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS shadow_settlements(
            execution_id TEXT PRIMARY KEY, intent_id TEXT UNIQUE NOT NULL,
            evidence_json TEXT NOT NULL, net_eur_minor INTEGER NOT NULL)""")
        def mark(status, value=None, rate=None):
            db.execute("INSERT OR REPLACE INTO shadow_marks VALUES(?,?,?,?,?,?)",
                       (key, now.isoformat(), obs.observed_at.isoformat() if value is not None else None,
                        value, rate.source_hash if rate is not None else None, status))
            return status

        if not Decimal(state.filled_quantity):
            return "NO_FILL"
        if action != "FLAT":
            remaining = Decimal(state.filled_quantity) - sum(
                Decimal(leg.filled_quantity) for leg in state.bracket_legs)
            rate = self.rates.get(key)
            if (not obs or obs.symbol != state.intent.symbol or Decimal(obs.position) != remaining
                    or not rate or remaining <= 0):
                return mark("UNAVAILABLE")
            try:
                value = mark_minor(state, obs.bid, obs.observed_at, now, rate, self.sizing)
            except (ValueError, ArithmeticError, TypeError):
                return mark("UNAVAILABLE")
            return mark("OPEN", value, rate)
        proof = self.proofs.get(key)
        prior = db.execute("SELECT execution_id,evidence_json FROM shadow_settlements "
                           "WHERE intent_id=?", (key,)).fetchone()
        if prior:
            saved = json.loads(prior[1])
            if saved["intent"] != state.intent.intent_hash:
                raise ValueError("shadow intent mismatch")
            if "fills" in saved:
                current = tuple(e for leg in state.bracket_legs for e in leg.execution_ids)
                if tuple(f["execution_id"] for f in saved["fills"]) != current:
                    raise ValueError("shadow bracket changed")
            elif obs.exit_execution_id and obs.exit_execution_id != prior[0]:
                raise ValueError("shadow close changed")
            if proof is not None:
                parts = (proof,) if isinstance(proof, Evidence) else proof
                expected = saved.get("fills", [dict(saved, execution_id=prior[0],
                                                    fees_eur_minor=saved.get("fees"))])
                if len(parts) != len(expected) or any(
                        (part.execution_id, part.fees_eur_minor, part.fx_rate.source_hash,
                         Decimal(part.fx_rate.quote_per_base)) !=
                        (fill["execution_id"], fill["fees_eur_minor"], fill["fx_hash"], Decimal(fill["fx"]))
                        for part, fill in zip(parts, expected)):
                    raise ValueError("shadow evidence changed")
            return mark("SETTLED")
        if not proof:
            return mark("PENDING")
        if state.bracket_status == "CLOSED":
            result = _bracket_result(db, state, proof, now, self.sizing, self.ledger._new_york_date)
            if result is None:
                return mark("PENDING")
            parts, _, pnl, details = result
            _unique_executions(db, [part.execution_id for part in parts])
            db.execute("INSERT INTO shadow_settlements VALUES(?,?,?,?)",
                       (parts[-1].execution_id, key, json.dumps(details, sort_keys=True),
                        int(pnl.to_integral_value(rounding=ROUND_FLOOR))))
        else:
            _settle_shadow_close(db, oms, key, proof, self.sizing, now)
        return mark("SETTLED")

def _unique_executions(db, ids):
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate shadow execution")
    for execution_id in ids:
        if db.execute("""SELECT 1 FROM shadow_settlements AS s
                WHERE s.execution_id=? OR EXISTS (
                    SELECT 1 FROM json_each(s.evidence_json, '$.fills') AS f
                    WHERE json_extract(f.value, '$.execution_id')=?)""",
                      (execution_id, execution_id)).fetchone():
            raise ValueError("shadow execution already settled")
