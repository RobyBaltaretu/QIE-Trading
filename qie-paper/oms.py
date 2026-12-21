#!/usr/bin/env python3
"""Durable, idempotent OMS contract for the first QIE Alpaca paper order."""

import datetime
import importlib.util
from pathlib import Path
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


_window_spec = importlib.util.spec_from_file_location(
    "qie_session_window", Path(__file__).resolve().parents[1] / "qie-research" / "session_window.py")
session_window = importlib.util.module_from_spec(_window_spec)
_window_spec.loader.exec_module(session_window)


def _load_sizing():
    path = Path(__file__).resolve().parents[1] / "qie-research" / "sizing.py"
    spec = importlib.util.spec_from_file_location("qie_release_sizing", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_sizing = _load_sizing()


OMS_SCHEMA = "qie.paper-oms.v1"
GENESIS_HASH = "0" * 64
MIN_REWARD_RISK = Decimal("1")


class OmsError(ValueError):
    pass


class IntentStatus(str, Enum):
    PREPARED = "PREPARED"
    SUBMITTING = "SUBMITTING"
    SUBMISSION_UNKNOWN = "SUBMISSION_UNKNOWN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PENDING_CANCEL = "PENDING_CANCEL"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"


class RecommendationRelease(NamedTuple):
    schema_version: str
    recommendation_id: str
    recommendation_hash: str
    strategy_id: str
    symbol: str
    side: str
    decision_at: datetime.datetime
    expires_at: datetime.datetime
    entry_price: str
    stop_price: str
    target_price: str
    quantity: str
    risk_minor: int
    notional_minor: int
    certification_hash: str
    risk_decision_hash: str
    reservation_id: str
    status: str
    eur_per_usd: str
    fx_source_hash: str


class OwnerPermit(NamedTuple):
    recommendation_hash: str
    approved_at: datetime.datetime
    expires_at: datetime.datetime
    nonce: str
    approval_hash: str


class OrderIntent(NamedTuple):
    schema_version: str
    intent_id: str
    client_order_id: str
    recommendation_hash: str
    symbol: str
    quantity: str
    limit_price: str
    stop_price: str
    target_price: str
    expires_at: datetime.datetime
    reservation_id: str
    risk_decision_hash: str
    intent_hash: str


class OmsState(NamedTuple):
    intent: OrderIntent
    status: IntentStatus
    broker_order_id: object
    broker_status: object
    filled_quantity: str
    average_fill_price: object
    execution_ids: tuple
    event_count: int
    head_hash: str
    group_id: object
    bracket_status: str
    bracket_legs: tuple


class BracketLegState(NamedTuple):
    role: str
    broker_order_id: str
    client_order_id: str
    broker_status: str
    filled_quantity: str
    average_fill_price: object
    execution_ids: tuple


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def flat_by(session_close):
    """Return the compulsory intraday exit deadline from a verified calendar close.

    A regular 16:00 ET close yields 15:55 ET. Early closes use the same
    five-minute safety buffer. Scheduling and broker reconciliation are A4.
    """
    closed = _utc(session_close)
    if closed is None:
        raise OmsError("session close must be timezone aware")
    return session_window.from_close(closed).flat_by


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise OmsError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise OmsError("%s is not finite" % name)
    return result


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _canonical(value):
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _permit_mac(key, release, approved_at, expires_at, nonce):
    if not isinstance(key, bytes) or len(key) < 32:
        raise OmsError("owner permit signing key is unavailable")
    if not all(hasattr(release, name) for name in RecommendationRelease._fields):
        raise OmsError("complete owner permit release required")
    payload = _canonical({
        "release": {name: getattr(release, name) for name in RecommendationRelease._fields},
        "approved_at": approved_at,
        "expires_at": expires_at,
        "nonce": nonce,
    }).encode("utf-8")
    return hmac.new(key, b"QIE/owner-permit/v3:" + payload, hashlib.sha256).hexdigest()


def create_owner_permit(release, reply, approved_at, permit_key,
                        ttl_seconds=300, nonce=None):
    recommendation_hash = getattr(release, "recommendation_hash", None)
    approved_at = _utc(approved_at)
    if not _is_hash(recommendation_hash) or approved_at is None:
        raise OmsError("owner permit provenance is invalid")
    expected = "AUTORIZO PAPER QIE %s" % recommendation_hash[:12]
    if reply != expected:
        raise OmsError("owner reply does not authorize this exact paper recommendation")
    if (not isinstance(ttl_seconds, int) or isinstance(ttl_seconds, bool)
            or not 1 <= ttl_seconds <= 900):
        raise OmsError("owner permit TTL is invalid")
    nonce = secrets.token_hex(16) if nonce is None else nonce
    if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise OmsError("owner permit nonce is invalid")
    expires = approved_at + datetime.timedelta(seconds=ttl_seconds)
    return OwnerPermit(
        recommendation_hash, approved_at, expires, nonce,
        _permit_mac(permit_key, release, approved_at, expires, nonce),
    )


def build_intent(release, permit, now, permit_key, *, preview_only=False):
    now = _utc(now)
    required_fields = set(RecommendationRelease._fields)
    if (not all(hasattr(release, field) for field in required_fields)
            or release.schema_version != "qie.recommendation-release.v1"
            or (release.status != "READY_FOR_OWNER_PAPER_APPROVAL"
                and not (preview_only is True and release.status == "PREVIEW_ONLY"))):
        raise OmsError("recommendation is not releasable to paper")
    if not isinstance(permit, OwnerPermit) or permit.recommendation_hash != release.recommendation_hash:
        raise OmsError("owner permit does not match recommendation")
    approved_at, permit_expires, release_expires = map(
        _utc, (permit.approved_at, permit.expires_at, release.expires_at),
    )
    if (approved_at is None or permit_expires is None
            or not isinstance(permit.nonce, str)
            or not re.fullmatch(r"[0-9a-f]{32}", permit.nonce)):
        raise OmsError("owner permit identity is invalid")
    expected_approval_hash = _permit_mac(
        permit_key, release, approved_at,
        permit_expires, permit.nonce,
    )
    if (not _is_hash(permit.approval_hash)
            or not hmac.compare_digest(permit.approval_hash, expected_approval_hash)):
        raise OmsError("owner permit integrity check failed")
    if (now is None or approved_at is None or permit_expires is None
            or release_expires is None or now < approved_at
            or now >= permit_expires or now >= release_expires):
        raise OmsError("owner permit or recommendation has expired")
    if (not all(_is_hash(value) for value in (
            release.recommendation_hash, release.certification_hash,
            release.risk_decision_hash, release.fx_source_hash)) or not str(release.reservation_id).strip()):
        raise OmsError("recommendation evidence is incomplete")
    if release.side != "LONG":
        raise OmsError("QIE paper v1 is long-only")
    quantity = _decimal(release.quantity, "quantity")
    entry = _decimal(release.entry_price, "entry")
    stop = _decimal(release.stop_price, "stop")
    target = _decimal(release.target_price, "target")
    if quantity != 1:
        raise OmsError("QIE paper v1 requires exactly one whole share")
    if not stop < entry < target:
        raise OmsError("paper bracket price geometry is invalid")
    if (target - entry) / (entry - stop) < MIN_REWARD_RISK:
        raise OmsError("paper bracket reward/risk is below the minimum")
    if (not isinstance(release.risk_minor, int) or isinstance(release.risk_minor, bool)
            or release.risk_minor <= 0 or release.risk_minor > 100
            or not isinstance(release.notional_minor, int)
            or isinstance(release.notional_minor, bool)
            or release.notional_minor <= 0 or release.notional_minor > _sizing.policy.SYMBOL_MINOR):
        raise OmsError("paper release exceeds EUR 1 risk or EUR 150 symbol exposure")
    try:
        amounts = _sizing.paper_amounts(entry, stop, release.eur_per_usd)
    except _sizing.SizingError as exc:
        raise OmsError("paper amount evidence invalid") from exc
    if (entry > _sizing.MAX_USD_NOTIONAL_PER_SYMBOL
            or not _sizing.within_symbol_budget(entry, release.eur_per_usd)
            or amounts != (release.risk_minor, release.notional_minor)):
        raise OmsError("paper amounts differ from recomputed risk or exposure")
    core = {
        "recommendation_hash": release.recommendation_hash,
        "symbol": release.symbol.strip().upper(),
        "quantity": format(quantity, "f"),
        "limit_price": format(entry, "f"),
        "stop_price": format(stop, "f"),
        "target_price": format(target, "f"),
        "expires_at": _utc(release.expires_at),
        "reservation_id": release.reservation_id,
        "risk_decision_hash": release.risk_decision_hash,
    }
    intent_hash = _hash(core)
    return OrderIntent(
        OMS_SCHEMA, "intent-" + intent_hash[:20], "qie-" + intent_hash[:28],
        release.recommendation_hash, core["symbol"], core["quantity"],
        core["limit_price"], core["stop_price"], core["target_price"],
        core["expires_at"], release.reservation_id, release.risk_decision_hash,
        intent_hash,
    )


def alpaca_bracket_payload(intent):
    validate_intent(intent)
    return {
        "symbol": intent.symbol,
        "qty": intent.quantity,
        "side": "buy",
        "type": "limit",
        "limit_price": intent.limit_price,
        "time_in_force": "day",
        "extended_hours": False,
        "client_order_id": intent.client_order_id,
        "order_class": "bracket",
        "take_profit": {"limit_price": intent.target_price},
        "stop_loss": {"stop_price": intent.stop_price},
    }


def validate_intent(intent):
    if not isinstance(intent, OrderIntent) or intent.schema_version != OMS_SCHEMA:
        raise OmsError("unsupported order intent")
    core = {
        "recommendation_hash": intent.recommendation_hash,
        "symbol": intent.symbol,
        "quantity": intent.quantity,
        "limit_price": intent.limit_price,
        "stop_price": intent.stop_price,
        "target_price": intent.target_price,
        "expires_at": intent.expires_at,
        "reservation_id": intent.reservation_id,
        "risk_decision_hash": intent.risk_decision_hash,
    }
    if (intent.intent_hash != _hash(core) or intent.intent_id != "intent-" + intent.intent_hash[:20]
            or intent.client_order_id != "qie-" + intent.intent_hash[:28]
            or not _is_hash(intent.recommendation_hash)
            or not _is_hash(intent.risk_decision_hash)):
        raise OmsError("order intent integrity check failed")
    quantity = _decimal(intent.quantity, "quantity")
    entry, stop, target = map(
        _decimal, (intent.limit_price, intent.stop_price, intent.target_price),
        ("entry", "stop", "target"),
    )
    if quantity != 1 or not stop < entry < target:
        raise OmsError("order intent geometry is invalid")
    if (target - entry) / (entry - stop) < MIN_REWARD_RISK:
        raise OmsError("order intent reward/risk is below the minimum")
    return True


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_oms_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            intent_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS paper_oms_by_intent
        ON paper_oms_events(intent_id, sequence)
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS paper_oms_one_prepared
        ON paper_oms_events(intent_id) WHERE event_type = 'PREPARED'
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS paper_oms_execution_dedup
        ON paper_oms_events(json_extract(payload_json, '$.execution_id'))
        WHERE event_type = 'FILL' AND json_extract(payload_json, '$.execution_id') IS NOT NULL
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS paper_oms_all_execution_dedup
        ON paper_oms_events(json_extract(payload_json, '$.execution_id'))
        WHERE event_type IN ('FILL', 'LEG_FILL')
          AND json_extract(payload_json, '$.execution_id') IS NOT NULL
    """)
    return connection


def _rows(connection, intent_id):
    return connection.execute(
        """SELECT event_type, payload_json, recorded_at, previous_hash, event_hash
           FROM paper_oms_events WHERE intent_id = ? ORDER BY sequence""",
        (intent_id,),
    ).fetchall()


def verify_chain(connection, intent_id):
    previous = GENESIS_HASH
    rows = _rows(connection, intent_id)
    for event_type, payload_json, recorded_at, previous_hash, event_hash in rows:
        expected = _hash({
            "intent_id": intent_id, "event_type": event_type,
            "payload_json": payload_json, "recorded_at": recorded_at,
            "previous_hash": previous_hash,
        })
        if previous_hash != previous or event_hash != expected:
            raise OmsError("OMS event chain integrity failure")
        previous = event_hash
    return previous, len(rows)


def _append(connection, intent_id, event_type, payload, recorded_at):
    recorded_at = _utc(recorded_at)
    if recorded_at is None:
        raise OmsError("OMS event timestamp is invalid")
    payload_json = _canonical(payload)
    connection.execute("BEGIN IMMEDIATE")
    try:
        previous, unused_count = verify_chain(connection, intent_id)
        event_hash = _hash({
            "intent_id": intent_id, "event_type": event_type,
            "payload_json": payload_json, "recorded_at": recorded_at.isoformat(),
            "previous_hash": previous,
        })
        connection.execute(
            """INSERT INTO paper_oms_events(
                   intent_id, event_type, payload_json, recorded_at,
                   previous_hash, event_hash
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (intent_id, event_type, payload_json, recorded_at.isoformat(),
             previous, event_hash),
        )
        # Reject invalid transitions under the write lock, before they can poison replay.
        _project(connection, intent_id)
        connection.execute("COMMIT")
        return event_hash
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise OmsError("duplicate OMS event") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise


def register_intent(connection, intent, recorded_at):
    validate_intent(intent)
    if _rows(connection, intent.intent_id):
        raise OmsError("order intent is already registered")
    return _append(connection, intent.intent_id, "PREPARED", {"intent": intent}, recorded_at)


def _project(connection, intent_id):
    head, count = verify_chain(connection, intent_id)
    rows = _rows(connection, intent_id)
    if not rows or rows[0][0] != "PREPARED":
        raise OmsError("order intent is not registered")
    intent = OrderIntent(**json.loads(rows[0][1])["intent"])
    intent = intent._replace(expires_at=datetime.datetime.fromisoformat(intent.expires_at))
    validate_intent(intent)
    status = IntentStatus.PREPARED
    broker_order_id = None
    broker_status = None
    filled = Decimal(0)
    fill_notional = Decimal(0)
    broker_filled = broker_average = Decimal(0)
    executions = []
    group_id = None
    legs = {}
    for event_type, payload_json, unused_at, unused_previous, unused_hash in rows[1:]:
        payload = json.loads(payload_json)
        if event_type == "SUBMIT_STARTED":
            if status != IntentStatus.PREPARED:
                raise OmsError("invalid OMS submit transition")
            status = IntentStatus.SUBMITTING
        elif event_type == "SUBMIT_UNKNOWN":
            if status != IntentStatus.SUBMITTING:
                raise OmsError("invalid OMS unknown transition")
            status = IntentStatus.SUBMISSION_UNKNOWN
        elif event_type == "CANCEL_REQUESTED":
            if status != IntentStatus.ACKNOWLEDGED or filled != 0:
                raise OmsError("invalid OMS cancel transition")
            status = IntentStatus.PENDING_CANCEL
        elif event_type in {"ACK", "RECONCILE"}:
            broker_order_id = payload["broker_order_id"]
            broker_status = payload["broker_status"]
            status = _broker_status(broker_status)
            if "filled_qty" in payload:
                broker_filled = _decimal(payload["filled_qty"], "broker quantity")
                broker_average = _decimal(payload["filled_avg_price"], "broker price")
        elif event_type == "DEFINITIVE_REJECT":
            if status != IntentStatus.SUBMITTING:
                raise OmsError("invalid OMS rejection transition")
            broker_status = "rejected"
            status = IntentStatus.REJECTED
        elif event_type == "FILL":
            if "broker_order_id" in payload:
                if broker_order_id is not None and payload["broker_order_id"] != broker_order_id:
                    raise OmsError("entry fill broker identity changed")
                broker_order_id = payload["broker_order_id"]
            execution_id = payload["execution_id"]
            if execution_id in executions:
                raise OmsError("duplicate fill in OMS chain")
            executions.append(execution_id)
            broker_status = payload.get("broker_status", broker_status)
            quantity = _decimal(payload["quantity"], "fill quantity")
            price = _decimal(payload["price"], "fill price")
            if quantity <= 0 or price <= 0:
                raise OmsError("fill values are invalid")
            if "filled_qty" in payload:
                cumulative = _decimal(payload["filled_qty"], "cumulative fill")
                average = _decimal(payload["filled_avg_price"], "average fill")
                if (not quantity <= cumulative <= Decimal(intent.quantity) or average <= 0
                        or (broker_status == "filled") != (cumulative == Decimal(intent.quantity))
                        or (quantity == cumulative and price != average)
                        or (quantity < cumulative and quantity * price >= cumulative * average)
                        or (cumulative == broker_filled and average != broker_average)):
                    raise OmsError("inconsistent cumulative entry evidence")
                if cumulative > broker_filled:
                    broker_filled, broker_average = cumulative, average
            filled += quantity
            fill_notional += quantity * price
            if filled > _decimal(intent.quantity, "intent quantity"):
                raise OmsError("fills exceed order quantity")
            status = (IntentStatus.FILLED if filled == _decimal(intent.quantity, "intent quantity")
                      else IntentStatus.PARTIALLY_FILLED)
        elif event_type == "BRACKET_SYNC":
            if broker_order_id is None or payload["broker_order_id"] != broker_order_id:
                raise OmsError("bracket snapshot does not match acknowledged entry order")
            if group_id is not None and payload["group_id"] != group_id:
                raise OmsError("bracket group ID changed")
            group_id = payload["group_id"]
            for item in payload["legs"]:
                previous = legs.get(item["role"])
                if previous is not None and previous["broker_order_id"] != item["broker_order_id"]:
                    raise OmsError("bracket leg broker order ID changed")
                leg = dict(item)
                leg["execution_ids"] = list(previous["execution_ids"]) if previous else []
                leg["snapshot_filled_quantity"] = item["filled_quantity"]
                leg["snapshot_average_fill_price"] = item["average_fill_price"]
                leg["stream_filled_quantity"] = (
                    previous["stream_filled_quantity"] if previous else "0"
                )
                leg["stream_fill_notional"] = (
                    previous["stream_fill_notional"] if previous else "0"
                )
                legs[item["role"]] = leg
        elif event_type in {"LEG_UPDATE", "LEG_FILL"}:
            role = payload["role"]
            if group_id is None or payload["group_id"] != group_id or role not in legs:
                raise OmsError("bracket leg event has no verified group")
            leg = legs[role]
            if payload["broker_order_id"] != leg["broker_order_id"]:
                raise OmsError("bracket leg broker order ID changed")
            leg["broker_status"] = payload["broker_status"]
            if event_type == "LEG_FILL":
                execution_id = payload["execution_id"]
                if execution_id in leg["execution_ids"]:
                    raise OmsError("duplicate bracket leg fill in OMS chain")
                leg["execution_ids"].append(execution_id)
                quantity = _decimal(payload["quantity"], "leg fill quantity")
                price = _decimal(payload["price"], "leg fill price")
                stream_quantity = _decimal(
                    leg["stream_filled_quantity"], "stream leg filled quantity",
                ) + quantity
                stream_notional = _decimal(
                    leg["stream_fill_notional"], "stream leg fill notional",
                ) + (quantity * price)
                if (quantity <= 0 or price <= 0
                        or stream_quantity > _decimal(intent.quantity, "intent quantity")):
                    raise OmsError("bracket leg fill values are invalid")
                leg["stream_filled_quantity"] = format(stream_quantity, "f")
                leg["stream_fill_notional"] = format(stream_notional, "f")
        else:
            raise OmsError("unknown OMS event")
    if broker_filled == filled and filled > 0 and broker_average != fill_notional / filled:
        raise OmsError("broker and streamed fill prices disagree")
    if broker_filled >= filled and broker_filled > 0:
        filled, fill_notional = broker_filled, broker_filled * broker_average
    if filled == Decimal(intent.quantity):
        status = IntentStatus.FILLED
    average = None if filled == 0 else format(fill_notional / filled, "f")
    projected_legs = []
    for unused_role, item in sorted(legs.items()):
        snapshot_quantity = _decimal(
            item["snapshot_filled_quantity"], "snapshot leg filled quantity",
        )
        stream_quantity = _decimal(
            item["stream_filled_quantity"], "stream leg filled quantity",
        )
        if stream_quantity >= snapshot_quantity and stream_quantity > 0:
            if (stream_quantity == snapshot_quantity and item["snapshot_average_fill_price"] is not None
                    and Decimal(item["snapshot_average_fill_price"]) !=
                    Decimal(item["stream_fill_notional"]) / stream_quantity):
                raise OmsError("broker and streamed exit prices disagree")
            effective_quantity = stream_quantity
            effective_average = format(
                _decimal(item["stream_fill_notional"], "stream leg fill notional")
                / stream_quantity, "f",
            )
        else:
            effective_quantity = snapshot_quantity
            effective_average = item["snapshot_average_fill_price"]
        projected_legs.append(BracketLegState(
            item["role"], item["broker_order_id"], item["client_order_id"],
            item["broker_status"], format(effective_quantity, "f"),
            effective_average, tuple(item["execution_ids"]),
        ))
    leg_states = tuple(projected_legs)
    if sum(Decimal(leg.filled_quantity) for leg in leg_states) > Decimal(intent.quantity):
        raise OmsError("combined exit fills exceed order quantity")
    bracket_status = _bracket_status(status, intent.quantity, leg_states, group_id)
    return OmsState(
        intent, status, broker_order_id, broker_status, format(filled, "f"),
        average, tuple(executions), count, head, group_id, bracket_status,
        leg_states,
    )


def _bracket_status(entry_status, quantity, legs, group_id):
    if group_id is None or {leg.role for leg in legs} != {"stop_loss", "take_profit"}:
        return "UNVERIFIED"
    if entry_status not in {IntentStatus.FILLED, IntentStatus.CANCELED}:
        return "ENTRY_PENDING"
    expected = _decimal(quantity, "intent quantity")
    if any(_decimal(leg.filled_quantity, "leg filled quantity") >= expected for leg in legs):
        return "CLOSED"
    failed = {"canceled", "expired", "rejected", "stopped", "suspended"}
    if any(leg.broker_status in failed for leg in legs):
        return "PROTECTION_ERROR"
    return "PROTECTED"


def _broker_status(value):
    mapping = {
        "new": IntentStatus.ACKNOWLEDGED,
        "accepted": IntentStatus.ACKNOWLEDGED,
        "pending_new": IntentStatus.ACKNOWLEDGED,
        "pending_cancel": IntentStatus.PENDING_CANCEL,
        "partially_filled": IntentStatus.PARTIALLY_FILLED,
        "filled": IntentStatus.FILLED,
        "canceled": IntentStatus.CANCELED,
        "expired": IntentStatus.CANCELED,
        "rejected": IntentStatus.REJECTED,
    }
    if value not in mapping:
        raise OmsError("unsupported broker order status")
    return mapping[value]


def mark_submit_started(connection, intent_id, recorded_at):
    state = _project(connection, intent_id)
    if state.status != IntentStatus.PREPARED:
        raise OmsError("intent is not ready to submit")
    recorded_at = _utc(recorded_at)
    if recorded_at is None or recorded_at >= state.intent.expires_at:
        raise OmsError("intent expired before submit")
    return _append(connection, intent_id, "SUBMIT_STARTED", {}, recorded_at)


def mark_submission_unknown(connection, intent_id, recorded_at, error_class):
    state = _project(connection, intent_id)
    if state.status != IntentStatus.SUBMITTING:
        raise OmsError("only an in-flight submit can become unknown")
    return _append(connection, intent_id, "SUBMIT_UNKNOWN", {
        "error_class": str(error_class),
    }, recorded_at)


def mark_definitive_reject(connection, intent_id, recorded_at, reason_code):
    state = _project(connection, intent_id)
    if state.status != IntentStatus.SUBMITTING:
        raise OmsError("only an in-flight submit can be definitively rejected")
    return _append(connection, intent_id, "DEFINITIVE_REJECT", {
        "reason_code": str(reason_code),
    }, recorded_at)


def acknowledge(connection, intent_id, broker_order_id, broker_status, recorded_at):
    state = _project(connection, intent_id)
    if state.status not in {IntentStatus.SUBMITTING, IntentStatus.SUBMISSION_UNKNOWN}:
        raise OmsError("intent cannot be acknowledged from current state")
    if not str(broker_order_id).strip():
        raise OmsError("broker order ID is missing")
    _broker_status(broker_status)
    return _append(connection, intent_id, "ACK", {
        "broker_order_id": str(broker_order_id), "broker_status": broker_status,
    }, recorded_at)


def reconcile(connection, intent_id, broker_order_id, broker_status, recorded_at,
              filled_qty=None, filled_avg_price=None):
    state = _project(connection, intent_id)
    if state.status == IntentStatus.PREPARED:
        raise OmsError("unsubmitted intent cannot reconcile to a broker order")
    if not str(broker_order_id).strip():
        raise OmsError("broker order ID is missing")
    if state.broker_order_id is not None and state.broker_order_id != broker_order_id:
        raise OmsError("broker entry identity changed")
    projected = _broker_status(broker_status)
    extra = {}
    if filled_qty is not None or filled_avg_price is not None:
        qty = _decimal(filled_qty, "broker quantity")
        avg = _decimal(filled_avg_price, "broker average") if qty else Decimal(0)
        if (not Decimal(state.filled_quantity) <= qty <= Decimal(state.intent.quantity)
                or (qty and avg <= 0) or (not qty and filled_avg_price not in (None, "", "0"))
                or (broker_status == "filled") != (qty == Decimal(state.intent.quantity))
                or (broker_status == "partially_filled" and not 0 < qty < 1)
                or (broker_status in {"canceled", "expired", "rejected"} and qty != 0)):
            raise OmsError("contradictory broker fill snapshot")
        extra = {"filled_qty": str(qty), "filled_avg_price": str(avg)}
    if state.status == IntentStatus.CANCELED and projected in {
            IntentStatus.FILLED, IntentStatus.PARTIALLY_FILLED} and extra:
        extra["alert"] = "FILL_AFTER_CANCEL"
    allowed = {
        IntentStatus.SUBMITTING: set(IntentStatus),
        IntentStatus.SUBMISSION_UNKNOWN: set(IntentStatus),
        IntentStatus.ACKNOWLEDGED: {
            IntentStatus.ACKNOWLEDGED, IntentStatus.PENDING_CANCEL, IntentStatus.PARTIALLY_FILLED,
            IntentStatus.FILLED, IntentStatus.CANCELED, IntentStatus.REJECTED,
        },
        IntentStatus.PENDING_CANCEL: {
            IntentStatus.PENDING_CANCEL, IntentStatus.PARTIALLY_FILLED,
            IntentStatus.FILLED, IntentStatus.CANCELED, IntentStatus.REJECTED,
        },
        IntentStatus.PARTIALLY_FILLED: {
            IntentStatus.PARTIALLY_FILLED, IntentStatus.FILLED,
            IntentStatus.CANCELED, IntentStatus.REJECTED,
        },
        IntentStatus.FILLED: {IntentStatus.FILLED},
        IntentStatus.CANCELED: {IntentStatus.CANCELED},
        IntentStatus.REJECTED: {IntentStatus.REJECTED},
    }
    if projected not in allowed.get(state.status, set()) and "alert" not in extra:
        raise OmsError("broker reconciliation would regress OMS state")
    return _append(connection, intent_id, "RECONCILE", {
        **extra,
        "broker_order_id": str(broker_order_id), "broker_status": broker_status,
    }, recorded_at)


def mark_cancel_requested(connection, intent_id, recorded_at):
    state = _project(connection, intent_id)
    if state.status != IntentStatus.ACKNOWLEDGED or state.filled_quantity != "0":
        raise OmsError("only an acknowledged unfilled entry can request cancellation")
    return _append(connection, intent_id, "CANCEL_REQUESTED", {}, recorded_at)


def sync_bracket(connection, intent_id, broker_order_id, group_id, legs, recorded_at):
    state = _project(connection, intent_id)
    if state.broker_order_id is None or str(broker_order_id) != state.broker_order_id:
        raise OmsError("bracket snapshot does not match acknowledged entry order")
    if not isinstance(group_id, str) or not group_id.strip() or len(group_id) > 128:
        raise OmsError("bracket group ID is invalid")
    if not isinstance(legs, (list, tuple)) or len(legs) != 2:
        raise OmsError("verified bracket requires exactly two exit legs")
    normalized = []
    roles = set()
    existing = {leg.role: leg for leg in state.bracket_legs}
    for item in legs:
        if not isinstance(item, dict):
            raise OmsError("bracket leg is invalid")
        role = item.get("role")
        if role not in {"take_profit", "stop_loss"} or role in roles:
            raise OmsError("bracket leg roles are invalid")
        roles.add(role)
        order_id = str(item.get("broker_order_id", "")).strip()
        client_order_id = str(item.get("client_order_id", "")).strip()
        broker_status = str(item.get("broker_status", "")).strip()
        if not order_id or not client_order_id or not broker_status:
            raise OmsError("bracket leg identity is incomplete")
        quantity = _decimal(item.get("quantity"), "bracket leg quantity")
        filled = _decimal(item.get("filled_quantity", "0"), "bracket leg filled quantity")
        if quantity != _decimal(state.intent.quantity, "intent quantity") or filled < 0 or filled > quantity:
            raise OmsError("bracket leg quantity does not match entry")
        average = item.get("average_fill_price")
        if filled > 0:
            average = format(_decimal(average, "bracket leg average fill price"), "f")
        elif average not in {None, "", "0", "0.0"}:
            raise OmsError("unfilled bracket leg has an average fill price")
        else:
            average = None
        previous = existing.get(role)
        if (previous is not None
                and (previous.broker_order_id != order_id
                     or previous.client_order_id != client_order_id
                     or filled < _decimal(previous.filled_quantity, "prior leg fill"))):
            raise OmsError("bracket snapshot would change identity or regress fills")
        normalized.append({
            "role": role, "broker_order_id": order_id,
            "client_order_id": client_order_id, "broker_status": broker_status,
            "filled_quantity": format(filled, "f"),
            "average_fill_price": average,
        })
    return _append(connection, intent_id, "BRACKET_SYNC", {
        "broker_order_id": state.broker_order_id, "group_id": group_id,
        "legs": sorted(normalized, key=lambda item: item["role"]),
    }, recorded_at)


def record_leg_update(connection, intent_id, group_id, role, broker_order_id,
                      broker_status, recorded_at, execution_id=None,
                      quantity=None, price=None):
    state = _project(connection, intent_id)
    matches = {leg.role: leg for leg in state.bracket_legs}
    leg = matches.get(role)
    if (state.group_id is None or group_id != state.group_id or leg is None
            or str(broker_order_id) != leg.broker_order_id
            or not str(broker_status).strip()):
        raise OmsError("bracket leg update does not match verified group")
    payload = {
        "group_id": group_id, "role": role,
        "broker_order_id": leg.broker_order_id,
        "broker_status": str(broker_status),
    }
    event_type = "LEG_UPDATE"
    if any(value is not None for value in (execution_id, quantity, price)):
        if not str(execution_id or "").strip():
            raise OmsError("bracket leg execution ID is missing")
        fill_quantity = _decimal(quantity, "leg fill quantity")
        fill_price = _decimal(price, "leg fill price")
        if fill_quantity <= 0 or fill_price <= 0:
            raise OmsError("bracket leg fill values are invalid")
        payload.update({
            "execution_id": str(execution_id),
            "quantity": format(fill_quantity, "f"),
            "price": format(fill_price, "f"),
        })
        event_type = "LEG_FILL"
    return _append(connection, intent_id, event_type, payload, recorded_at)


def record_fill(connection, intent_id, execution_id, quantity, price, recorded_at, broker_status=None,
                filled_qty=None, filled_avg_price=None, *, broker_order_id=None):
    state = _project(connection, intent_id)
    first_ack = (state.status in {IntentStatus.SUBMITTING, IntentStatus.SUBMISSION_UNKNOWN}
                 and isinstance(broker_order_id, str) and bool(broker_order_id.strip()))
    if not first_ack and state.status not in {
            IntentStatus.ACKNOWLEDGED, IntentStatus.PARTIALLY_FILLED,
            IntentStatus.PENDING_CANCEL, IntentStatus.CANCELED, IntentStatus.FILLED}:
        raise OmsError("fill is invalid for current OMS state")
    if not isinstance(execution_id, str) or not execution_id.strip():
        raise OmsError("execution ID is missing")
    qty = _decimal(quantity, "fill quantity")
    if qty <= 0 or _decimal(price, "fill price") <= 0 or qty > Decimal(state.intent.quantity):
        raise OmsError("invalid fill")
    if broker_status is not None and broker_status not in {"filled", "partially_filled"}:
        raise OmsError("inconsistent fill status")
    extra = {}
    if filled_qty is not None or filled_avg_price is not None:
        if broker_status is None:
            raise OmsError("cumulative fill requires broker status")
        extra = {"filled_qty": str(_decimal(filled_qty, "cumulative quantity")),
                 "filled_avg_price": str(_decimal(filled_avg_price, "average price"))}
    return _append(connection, intent_id, "FILL", {
        **extra,
        **({"broker_order_id": broker_order_id} if broker_order_id else {}),
        **({"broker_status": broker_status} if broker_status else {}),
        **({"alert": "FILL_AFTER_CANCEL"} if state.status == IntentStatus.CANCELED else {}),
        "execution_id": str(execution_id), "quantity": str(quantity),
        "price": str(price),
    }, recorded_at)


def get_state(connection, intent_id):
    return _project(connection, intent_id)


def find_by_client_order_id(connection, client_order_id):
    if not isinstance(client_order_id, str) or not client_order_id.startswith("qie-"):
        raise OmsError("client order ID is invalid")
    rows = connection.execute(
        """SELECT DISTINCT intent_id FROM paper_oms_events
           WHERE event_type = 'PREPARED'
             AND json_extract(payload_json, '$.intent.client_order_id') = ?""",
        (client_order_id,),
    ).fetchall()
    if len(rows) != 1:
        raise OmsError("client order ID does not identify one OMS intent")
    return _project(connection, rows[0][0])


def find_by_group_id(connection, group_id):
    if not isinstance(group_id, str) or not group_id.strip():
        raise OmsError("bracket group ID is invalid")
    rows = connection.execute(
        """SELECT DISTINCT intent_id FROM paper_oms_events
           WHERE event_type = 'BRACKET_SYNC'
             AND json_extract(payload_json, '$.group_id') = ?""",
        (group_id,),
    ).fetchall()
    if len(rows) != 1:
        raise OmsError("bracket group ID does not identify one OMS intent")
    return _project(connection, rows[0][0])


def list_states(connection):
    intent_ids = connection.execute(
        "SELECT DISTINCT intent_id FROM paper_oms_events ORDER BY intent_id"
    ).fetchall()
    return tuple(_project(connection, row[0]) for row in intent_ids)
