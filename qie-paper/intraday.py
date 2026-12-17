"""Shadow-only intraday supervision. No credentials or network transport."""

import datetime as dt
import hashlib
import json
from decimal import Decimal, ROUND_CEILING
from typing import NamedTuple


class Observation(NamedTuple):
    symbol: str
    observed_at: dt.datetime
    position: str
    bid: str
    other_open_orders: int
    exit_client_id: str = ""
    exit_execution_id: str = ""
    exit_fill_price: str = ""


def _emit(db, intent, action, key, payload, now):
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    inserted = db.execute(
        """INSERT INTO shadow_actions VALUES(?,?,?,?,?)
           ON CONFLICT(intent_id, action_key) DO NOTHING""",
        (intent.intent_id, key, action, encoded, now.isoformat()))
    return (action, payload) if inserted.rowcount else ("RECONCILE", None)


def supervise(db, oms, intent_id, session_open, session_close, now, observation):
    """Run on each clock tick and after recovery. Consume only simulated observations."""
    if any(t.utcoffset() is None for t in (session_open, session_close, now)):
        raise ValueError("timezone required")
    deadline = oms.flat_by(session_close)
    if not session_open < deadline or now < session_open:
        raise ValueError("invalid or unopened session")
    db.execute("""CREATE TABLE IF NOT EXISTS shadow_actions(
        intent_id TEXT, action_key TEXT, action TEXT, payload TEXT, created_at TEXT,
        PRIMARY KEY(intent_id, action_key))""")
    db.execute("BEGIN IMMEDIATE")
    try:
        state = oms.get_state(db, intent_id)
        intent = state.intent
        if not session_open <= intent.expires_at <= session_close:
            raise ValueError("entry outside session")
        result = _decide(db, state, deadline, session_close, now, observation)
        db.execute("COMMIT")
        return result
    except Exception:
        db.execute("ROLLBACK")
        raise


def _decide(db, state, deadline, close, now, obs):
    intent = state.intent
    status = state.status.value
    if db.execute("SELECT 1 FROM shadow_actions WHERE intent_id=? AND action_key='confirmed'",
                  (intent.intent_id,)).fetchone():
        return "FLAT", None
    if status in {"CANCELED", "REJECTED"} and not Decimal(state.filled_quantity):
        return "ENTRY_TERMINAL", None
    if state.bracket_status == "CLOSED" and sum(
            Decimal(leg.filled_quantity) for leg in state.bracket_legs) == 1:
        if obs and obs.symbol == intent.symbol and obs.other_open_orders == 0 and Decimal(obs.position) == 0 and (
                dt.timedelta(0) <= now - obs.observed_at <= dt.timedelta(seconds=5)):
            return "FLAT", None
    if obs and obs.exit_execution_id:
        row = db.execute(
            "SELECT payload, created_at FROM shadow_actions WHERE intent_id=? AND action_key='exit'",
            (intent.intent_id,)).fetchone()
        if row:
            order = json.loads(row[0])
            if (obs.exit_client_id == order["client_order_id"] and obs.symbol == intent.symbol
                    and Decimal(obs.position) == 0 and obs.other_open_orders == 0
                    and dt.datetime.fromisoformat(row[1]) <= obs.observed_at <= now
                    and now - obs.observed_at <= dt.timedelta(seconds=5)
                    and Decimal(obs.exit_fill_price).is_finite()
                    and Decimal(obs.exit_fill_price) >= Decimal(order["limit_price"])):
                _emit(db, intent, "FLAT", "confirmed", obs._asdict() | {
                    "observed_at": obs.observed_at.isoformat()}, now)
                return "FLAT", None
    if now >= close - dt.timedelta(minutes=2):
        return _emit(db, intent, "KILL_SWITCH", "overdue", {"reason": "FLAT_UNVERIFIED"}, now)
    if status == "ACKNOWLEDGED" and Decimal(state.filled_quantity) == 0:
        if now < min(intent.expires_at, close - dt.timedelta(minutes=15)):
            return "WAIT_ENTRY", None
        return _emit(db, intent, "CANCEL_ENTRY", "entry", {"id": state.broker_order_id}, now)
    if status != "FILLED" or Decimal(state.filled_quantity) != 1:
        return "RECONCILE", None
    if now < deadline:
        return ("HOLD" if state.bracket_status == "PROTECTED" else "RECONCILE"), None
    if (not obs or obs.symbol != intent.symbol or obs.other_open_orders != 0
            or not dt.timedelta(0) <= now - obs.observed_at <= dt.timedelta(seconds=5)
            or len(state.bracket_legs) != 2):
        return "RECONCILE", None
    if any(Decimal(leg.filled_quantity) for leg in state.bracket_legs):
        return "RECONCILE", None
    previous = db.execute(
        "SELECT payload FROM shadow_actions WHERE intent_id=? AND action_key='exit'",
        (intent.intent_id,)).fetchone()
    if previous:
        return "RECONCILE", json.loads(previous[0])
    bid = Decimal(obs.bid)
    if Decimal(obs.position) != 1 or not bid.is_finite() or bid < Decimal("0.03"):
        return "RECONCILE", None
    for leg in state.bracket_legs:
        if leg.broker_status in {"canceled", "expired", "rejected"}:
            continue
        if leg.broker_status not in {"new", "accepted", "held"}:
            return "RECONCILE", None
        return _emit(db, intent, "CANCEL_LEG", leg.role, {"id": leg.broker_order_id}, now)
    # Research assumption: maximum two cents below the observed bid.
    limit = (bid - Decimal("0.02")).quantize(Decimal("0.01"), rounding=ROUND_CEILING)
    identity = hashlib.sha256(("flat-by/" + intent.intent_hash).encode()).hexdigest()
    return _emit(db, intent, "FLAT_BY", "exit", {
        "client_order_id": "qie-" + identity[:28], "symbol": intent.symbol,
        "type": "limit", "side": "sell", "qty": "1", "time_in_force": "day",
        "limit_price": str(limit), "extended_hours": False}, now)
