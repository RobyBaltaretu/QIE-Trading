#!/usr/bin/env python3
"""Durable, idempotent OMS contract for the first QIE Alpaca paper order."""

import datetime
import hashlib
import json
import sqlite3
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


OMS_SCHEMA = "qie.paper-oms.v1"
GENESIS_HASH = "0" * 64


class OmsError(ValueError):
    pass


class IntentStatus(str, Enum):
    PREPARED = "PREPARED"
    SUBMITTING = "SUBMITTING"
    SUBMISSION_UNKNOWN = "SUBMISSION_UNKNOWN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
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


class OwnerPermit(NamedTuple):
    recommendation_hash: str
    approved_at: datetime.datetime
    expires_at: datetime.datetime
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


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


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


def create_owner_permit(recommendation_hash, reply, approved_at, ttl_seconds=300):
    approved_at = _utc(approved_at)
    if not _is_hash(recommendation_hash) or approved_at is None:
        raise OmsError("owner permit provenance is invalid")
    expected = "AUTORIZO PAPER QIE %s" % recommendation_hash[:12]
    if reply != expected:
        raise OmsError("owner reply does not authorize this exact paper recommendation")
    if (not isinstance(ttl_seconds, int) or isinstance(ttl_seconds, bool)
            or not 1 <= ttl_seconds <= 900):
        raise OmsError("owner permit TTL is invalid")
    expires = approved_at + datetime.timedelta(seconds=ttl_seconds)
    return OwnerPermit(
        recommendation_hash, approved_at, expires,
        _hash({"reply": reply, "approved_at": approved_at, "expires_at": expires}),
    )


def build_intent(release, permit, now):
    now = _utc(now)
    required_fields = set(RecommendationRelease._fields)
    if (not all(hasattr(release, field) for field in required_fields)
            or release.schema_version != "qie.recommendation-release.v1"
            or release.status != "READY_FOR_OWNER_PAPER_APPROVAL"):
        raise OmsError("recommendation is not releasable to paper")
    if not isinstance(permit, OwnerPermit) or permit.recommendation_hash != release.recommendation_hash:
        raise OmsError("owner permit does not match recommendation")
    approved_at, permit_expires, release_expires = map(
        _utc, (permit.approved_at, permit.expires_at, release.expires_at),
    )
    expected_reply = "AUTORIZO PAPER QIE %s" % release.recommendation_hash[:12]
    expected_approval_hash = _hash({
        "reply": expected_reply, "approved_at": approved_at,
        "expires_at": permit_expires,
    }) if approved_at is not None and permit_expires is not None else None
    if permit.approval_hash != expected_approval_hash:
        raise OmsError("owner permit integrity check failed")
    if (now is None or approved_at is None or permit_expires is None
            or release_expires is None or now < approved_at
            or now > permit_expires or now > release_expires):
        raise OmsError("owner permit or recommendation has expired")
    if (not all(_is_hash(value) for value in (
            release.recommendation_hash, release.certification_hash,
            release.risk_decision_hash)) or not str(release.reservation_id).strip()):
        raise OmsError("recommendation evidence is incomplete")
    if release.side != "LONG":
        raise OmsError("QIE paper v1 is long-only")
    quantity = _decimal(release.quantity, "quantity")
    entry = _decimal(release.entry_price, "entry")
    stop = _decimal(release.stop_price, "stop")
    target = _decimal(release.target_price, "target")
    if quantity != quantity.to_integral_value() or quantity < 1:
        raise OmsError("first QIE paper order requires whole-share quantity")
    if not stop < entry < target:
        raise OmsError("paper bracket price geometry is invalid")
    if (not isinstance(release.risk_minor, int) or isinstance(release.risk_minor, bool)
            or release.risk_minor <= 0 or release.risk_minor > 100
            or not isinstance(release.notional_minor, int)
            or isinstance(release.notional_minor, bool)
            or release.notional_minor <= 0 or release.notional_minor > 5000):
        raise OmsError("paper release exceeds EUR 1 risk or EUR 50 symbol exposure")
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
    if quantity < 1 or quantity != quantity.to_integral_value() or not stop < entry < target:
        raise OmsError("order intent geometry is invalid")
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
    executions = []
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
        elif event_type in {"ACK", "RECONCILE"}:
            broker_order_id = payload["broker_order_id"]
            broker_status = payload["broker_status"]
            status = _broker_status(broker_status)
        elif event_type == "DEFINITIVE_REJECT":
            if status != IntentStatus.SUBMITTING:
                raise OmsError("invalid OMS rejection transition")
            broker_status = "rejected"
            status = IntentStatus.REJECTED
        elif event_type == "FILL":
            execution_id = payload["execution_id"]
            if execution_id in executions:
                raise OmsError("duplicate fill in OMS chain")
            executions.append(execution_id)
            quantity = _decimal(payload["quantity"], "fill quantity")
            price = _decimal(payload["price"], "fill price")
            if quantity <= 0 or price <= 0:
                raise OmsError("fill values are invalid")
            filled += quantity
            fill_notional += quantity * price
            if filled > _decimal(intent.quantity, "intent quantity"):
                raise OmsError("fills exceed order quantity")
            status = (IntentStatus.FILLED if filled == _decimal(intent.quantity, "intent quantity")
                      else IntentStatus.PARTIALLY_FILLED)
        else:
            raise OmsError("unknown OMS event")
    average = None if filled == 0 else format(fill_notional / filled, "f")
    return OmsState(
        intent, status, broker_order_id, broker_status, format(filled, "f"),
        average, tuple(executions), count, head,
    )


def _broker_status(value):
    mapping = {
        "new": IntentStatus.ACKNOWLEDGED,
        "accepted": IntentStatus.ACKNOWLEDGED,
        "pending_new": IntentStatus.ACKNOWLEDGED,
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
    if recorded_at is None or recorded_at > state.intent.expires_at:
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


def reconcile(connection, intent_id, broker_order_id, broker_status, recorded_at):
    state = _project(connection, intent_id)
    if state.status == IntentStatus.PREPARED:
        raise OmsError("unsubmitted intent cannot reconcile to a broker order")
    if not str(broker_order_id).strip():
        raise OmsError("broker order ID is missing")
    projected = _broker_status(broker_status)
    allowed = {
        IntentStatus.SUBMITTING: set(IntentStatus),
        IntentStatus.SUBMISSION_UNKNOWN: set(IntentStatus),
        IntentStatus.ACKNOWLEDGED: {
            IntentStatus.ACKNOWLEDGED, IntentStatus.PARTIALLY_FILLED,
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
    if projected not in allowed.get(state.status, set()):
        raise OmsError("broker reconciliation would regress OMS state")
    return _append(connection, intent_id, "RECONCILE", {
        "broker_order_id": str(broker_order_id), "broker_status": broker_status,
    }, recorded_at)


def record_fill(connection, intent_id, execution_id, quantity, price, recorded_at):
    state = _project(connection, intent_id)
    if state.status not in {
            IntentStatus.ACKNOWLEDGED, IntentStatus.PARTIALLY_FILLED,
            IntentStatus.FILLED}:
        raise OmsError("fill is invalid for current OMS state")
    if not str(execution_id).strip():
        raise OmsError("execution ID is missing")
    return _append(connection, intent_id, "FILL", {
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


def list_states(connection):
    intent_ids = connection.execute(
        "SELECT DISTINCT intent_id FROM paper_oms_events ORDER BY intent_id"
    ).fetchall()
    return tuple(_project(connection, row[0]) for row in intent_ids)
