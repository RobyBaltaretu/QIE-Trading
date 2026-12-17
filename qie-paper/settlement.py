"""Reconcile one confirmed bracket exit with the risk ledger, then release exposure."""

import datetime as dt
import json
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
    if state.bracket_status != "CLOSED":
        raise ValueError("bracket exit required")
    rec = state.intent.recommendation_hash
    ledger.verify(runtime.risk)
    prior = runtime.risk.execute(
        "SELECT entity_id,payload_json FROM paper_risk_events WHERE event_type='SETTLEMENT' "
        "AND json_extract(payload_json,'$.recommendation_hash')=?", (rec,)).fetchone()
    if prior:
        details = json.loads(prior[1])["details"]
        if (details["intent"] != state.intent.intent_hash or
                (evidence and (prior[0] != evidence.execution_id or
                               evidence.fees_eur_minor != details["fees_eur_minor"] or
                               evidence.fx_rate.source_hash != details["fx_hash"]))):
            raise ValueError("settlement conflict")
        modules["reservations"].release(runtime.reservations, state.intent.reservation_id,
                                        closed_intent=state.intent)
        return "ALREADY_SETTLED"
    ledger._append(runtime.risk, "SETTLEMENT_PENDING", rec, now,
                   {"recommendation_hash": rec, "execution_id": None})
    exits = [leg for leg in state.bracket_legs if Decimal(leg.filled_quantity)]
    if (not isinstance(evidence, Evidence) or len(exits) != 1
            or Decimal(state.filled_quantity) != 1 or not state.average_fill_price
            or Decimal(exits[0].filled_quantity) != 1 or exits[0].broker_status != "filled"
            or exits[0].execution_ids != (evidence.execution_id,)
            or Decimal(evidence.position_qty) != 0
            or type(evidence.fees_eur_minor) is not int or evidence.fees_eur_minor < 0
            or not dt.timedelta(0) <= now - evidence.observed_at <= dt.timedelta(seconds=5)):
        return "PENDING"
    event = runtime.oms.execute(
        "SELECT recorded_at,payload_json FROM paper_oms_events WHERE intent_id=? "
        "AND event_type='LEG_FILL' AND json_extract(payload_json,'$.execution_id')=?",
        (intent_id, evidence.execution_id)).fetchone()
    at = dt.datetime.fromisoformat(event[0])
    payload = json.loads(event[1])
    entry, exit_price = Decimal(state.average_fill_price), Decimal(exits[0].average_fill_price)
    if (at > evidence.observed_at or Decimal(payload["quantity"]) != 1
            or Decimal(payload["price"]) != exit_price or exit_price <= 0):
        raise ValueError("inconsistent exit evidence")
    fx = modules["sizing"]._validate_fx(evidence.fx_rate, at)
    pnl = int(((exit_price - entry) * fx * 100).to_integral_value(
        rounding=ROUND_FLOOR)) - evidence.fees_eur_minor
    ledger.record_settlement(
        runtime.risk, rec, ledger._new_york_date(at).isoformat(), pnl, at,
        execution_id=evidence.execution_id,
        details={"intent": state.intent.intent_hash, "entry": str(entry), "exit": str(exit_price),
                 "fx": str(fx), "fx_hash": evidence.fx_rate.source_hash,
                 "fees_eur_minor": evidence.fees_eur_minor})
    modules["reservations"].release(runtime.reservations, state.intent.reservation_id,
                                    closed_intent=state.intent)
    return "SETTLED"
