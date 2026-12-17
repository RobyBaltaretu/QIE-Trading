#!/usr/bin/env python3
"""Atomic reservation stores for the research-only QIE gateway.

The in-memory book is the executable reference. ``SQLiteReservationStore`` is
the approved local durable adapter. Neither has network, broker, paper, live,
or order-submission capability.
"""

import datetime
import hashlib
import importlib.util
import json
import math
import os
import shutil
import sqlite3
import tempfile
import threading
from enum import Enum
from typing import NamedTuple, Optional, Protocol, Tuple, runtime_checkable


_spec = importlib.util.spec_from_file_location(
    "qie_reservation_gateway", os.path.join(os.path.dirname(__file__), "gateway.py"))
gateway = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gateway)


PORTFOLIO_SCHEMA = "qie.portfolio-snapshot.v1"
RESERVATION_SCHEMA = "qie.risk-reservation.v2"
AUTHORIZATION_SCHEMA = "qie.research-authorization.v1"
RESEARCH_ONLY = "RESEARCH_ONLY"


class Outcome(str, Enum):
    RESERVED_RESEARCH = "RESERVED_RESEARCH"
    AUTHORIZED_RESEARCH = "AUTHORIZED_RESEARCH"
    CONSUMED_RESEARCH = "CONSUMED_RESEARCH"
    RELEASED = "RELEASED"
    IDEMPOTENT = "IDEMPOTENT"
    NO_TRADE = "NO_TRADE"
    BLOCK = "BLOCK"


class Reason(str, Enum):
    OK_RESERVED = "OK_RESERVED"
    OK_AUTHORIZED = "OK_AUTHORIZED"
    OK_CONSUMED = "OK_CONSUMED"
    OK_RELEASED = "OK_RELEASED"
    OK_IDEMPOTENT = "OK_IDEMPOTENT"
    MODE_NOT_ALLOWED = "MODE_NOT_ALLOWED"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    NUMERIC_INVALID = "NUMERIC_INVALID"
    TIMESTAMP_INVALID = "TIMESTAMP_INVALID"
    PORTFOLIO_MISMATCH = "PORTFOLIO_MISMATCH"
    PORTFOLIO_UNRECONCILED = "PORTFOLIO_UNRECONCILED"
    PORTFOLIO_STALE = "PORTFOLIO_STALE"
    PORTFOLIO_HASH_MISMATCH = "PORTFOLIO_HASH_MISMATCH"
    PORTFOLIO_INCONSISTENT = "PORTFOLIO_INCONSISTENT"
    DECISION_NOT_PASS = "DECISION_NOT_PASS"
    REQUEST_EXPIRED = "REQUEST_EXPIRED"
    RISK_LIMIT = "RISK_LIMIT"
    CASH_LIMIT = "CASH_LIMIT"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    RESERVATION_NOT_FOUND = "RESERVATION_NOT_FOUND"
    RESERVATION_TERMINAL = "RESERVATION_TERMINAL"
    AUTHORIZATION_CONFLICT = "AUTHORIZATION_CONFLICT"
    AUTHORIZATION_MISMATCH = "AUTHORIZATION_MISMATCH"
    AUTHORIZATION_EXPIRED = "AUTHORIZATION_EXPIRED"
    AUTHORIZATION_REPLAY = "AUTHORIZATION_REPLAY"


class LedgerIntegrityError(Exception):
    pass


class StorageUnavailableError(Exception):
    """The store could not prove an atomic durable result."""


class PositionSnapshot(NamedTuple):
    symbol: str
    quantity: float
    market_value: float
    risk_amount: float


class OpenOrderSnapshot(NamedTuple):
    order_id: str
    symbol: str
    side: str
    remaining_quantity: float
    reserved_cash: float
    reserved_risk: float
    status: str


class PortfolioSnapshot(NamedTuple):
    schema_version: str
    snapshot_id: str
    account_id: str
    as_of: datetime.datetime
    reconciled: bool
    cash: float
    daily_loss: float
    daily_risk_limit: float
    positions: Tuple[PositionSnapshot, ...]
    open_orders: Tuple[OpenOrderSnapshot, ...]
    positions_hash: str
    open_orders_hash: str
    reserved_cash: float
    reserved_risk: float


class ReservationRequest(NamedTuple):
    schema_version: str
    reservation_id: str
    mode: str
    portfolio_snapshot_id: str
    decision_hash: str
    decision_verdict: str
    order_intent_hash: str
    risk_amount: float
    cash_amount: float
    issued_at: datetime.datetime
    expires_at: datetime.datetime
    snapshot: Optional[gateway.RiskSnapshot] = None


class ResearchAuthorization(NamedTuple):
    schema_version: str
    authorization_id: str
    reservation_id: str
    nonce: str
    order_intent_hash: str
    decision_hash: str
    issued_at: datetime.datetime
    expires_at: datetime.datetime
    mode: str = RESEARCH_ONLY


class LedgerEvent(NamedTuple):
    sequence: int
    event_type: str
    entity_id: str
    at: datetime.datetime
    payload: object
    payload_hash: str
    previous_hash: str
    event_hash: str


class Result(NamedTuple):
    outcome: Outcome
    reason: Reason
    reservation_id: Optional[str]
    active_risk: float
    active_cash: float
    authorization: Optional[ResearchAuthorization] = None


@runtime_checkable
class ReservationStore(Protocol):
    """Backend-neutral behavior a future durable adapter must preserve."""

    def reserve(self, portfolio, request, now, portfolio_ttl_seconds=30): ...
    def issue_authorization(self, reservation_id, authorization_id, nonce, now, ttl_seconds=15): ...
    def consume_authorization(self, token, order_intent_hash, now): ...
    def release(self, reservation_id, now): ...
    def events(self): ...
    def head_hash(self): ...


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _finite(value, minimum=0.0, strict=False):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        return False
    return float(value) > minimum if strict else float(value) >= minimum


def _jsonable(item):
    if isinstance(item, datetime.datetime):
        return item.isoformat()
    if isinstance(item, Enum):
        return item.value
    if isinstance(item, tuple) and hasattr(item, "_fields"):
        return {key: _jsonable(getattr(item, key)) for key in item._fields}
    if isinstance(item, (tuple, list)):
        return [_jsonable(child) for child in item]
    if isinstance(item, dict):
        return {str(key): _jsonable(child) for key, child in item.items()}
    return item


def _canonical_json(value):
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False)


def _canonical_hash(value):
    blob = _canonical_json(value)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def decision_digest(request):
    """Research evidence binding, never a credential or an order permit."""
    decision = gateway.evaluate(request.snapshot)
    return _canonical_hash((request._replace(decision_hash=""), decision))


def _verified_decision(request, now):
    snapshot = request.snapshot
    try:
        if (not isinstance(snapshot, gateway.RiskSnapshot)
                or not isinstance(snapshot.quote, gateway.QuoteSnapshot)
                or snapshot.snapshot_id != request.portfolio_snapshot_id
                or not all(type(flag) is bool for flag in (
                    snapshot.session_open, snapshot.daily_risk_known,
                    snapshot.evidence_approved, snapshot.kill_switch))):
            return None
        decision = gateway.evaluate(snapshot)
        if (decision.verdict != gateway.Verdict.PASS_RESEARCH
                or decision.verdict.value != request.decision_verdict
                or decision.issued_at != request.issued_at
                or not decision.issued_at <= now < decision.expires_at
                or request.decision_hash != decision_digest(request)):
            return None
        return decision
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def collection_hash(items):
    """Canonical hash for an immutable position or open-order collection."""
    return _canonical_hash(tuple(items))


ZERO_HASH = "0" * 64


def _event_hash(sequence, event_type, entity_id, at, payload_hash, previous_hash):
    return _canonical_hash({
        "sequence": sequence,
        "event_type": event_type,
        "entity_id": entity_id,
        "at": at,
        "payload_hash": payload_hash,
        "previous_hash": previous_hash,
    })


def verify_event_chain(events, expected_head=None):
    """Verify internal hashes and, with a trusted head, detect tail truncation."""
    previous_hash = ZERO_HASH
    for sequence, event in enumerate(events, 1):
        if event.sequence != sequence or _utc(event.at) is None:
            raise LedgerIntegrityError("invalid event sequence or timestamp at %d" % sequence)
        if event.previous_hash != previous_hash:
            raise LedgerIntegrityError("broken previous hash at event %d" % sequence)
        payload_hash = _canonical_hash(event.payload)
        if event.payload_hash != payload_hash:
            raise LedgerIntegrityError("payload hash mismatch at event %d" % sequence)
        expected = _event_hash(sequence, event.event_type, event.entity_id,
                               event.at, payload_hash, previous_hash)
        if event.event_hash != expected:
            raise LedgerIntegrityError("event hash mismatch at event %d" % sequence)
        previous_hash = event.event_hash
    if expected_head is not None and previous_hash != expected_head:
        raise LedgerIntegrityError("ledger head mismatch")
    return True


def _portfolio_consistent(portfolio):
    if portfolio.positions_hash != collection_hash(portfolio.positions):
        return False, Reason.PORTFOLIO_HASH_MISMATCH
    if portfolio.open_orders_hash != collection_hash(portfolio.open_orders):
        return False, Reason.PORTFOLIO_HASH_MISMATCH

    symbols = []
    for position in portfolio.positions:
        symbol = str(position.symbol).strip().upper()
        if (not symbol or not _finite(abs(position.quantity), strict=True)
                or not _finite(position.market_value) or not _finite(position.risk_amount)):
            return False, Reason.PORTFOLIO_INCONSISTENT
        symbols.append(symbol)
    if len(symbols) != len(set(symbols)):
        return False, Reason.PORTFOLIO_INCONSISTENT

    order_ids = []
    for order in portfolio.open_orders:
        if (not str(order.order_id).strip() or not str(order.symbol).strip()
                or str(order.side).upper() not in {"BUY", "SELL"}
                or str(order.status).upper() not in {"OPEN", "PENDING", "PARTIALLY_FILLED"}
                or not _finite(order.remaining_quantity, strict=True)
                or not _finite(order.reserved_cash) or not _finite(order.reserved_risk)):
            return False, Reason.PORTFOLIO_INCONSISTENT
        order_ids.append(str(order.order_id))
    if len(order_ids) != len(set(order_ids)):
        return False, Reason.PORTFOLIO_INCONSISTENT

    order_cash = round(sum(order.reserved_cash for order in portfolio.open_orders), 10)
    order_risk = round(sum(order.reserved_risk for order in portfolio.open_orders), 10)
    if (abs(order_cash - portfolio.reserved_cash) > 1e-9
            or abs(order_risk - portfolio.reserved_risk) > 1e-9):
        return False, Reason.PORTFOLIO_INCONSISTENT
    return True, None


class ReservationBook:
    """Thread-safe executable contract for atomic research reservations."""

    def __init__(self):
        self._lock = threading.RLock()
        self._reservations = {}
        self._authorizations = {}
        self._authorization_by_reservation = {}
        self._events = []

    def events(self):
        with self._lock:
            return tuple(self._events)

    def head_hash(self):
        with self._lock:
            return self._events[-1].event_hash if self._events else ZERO_HASH

    def _append(self, event_type, entity_id, at, payload):
        sequence = len(self._events) + 1
        payload_hash = _canonical_hash(payload)
        previous_hash = self._events[-1].event_hash if self._events else ZERO_HASH
        event_hash = _event_hash(sequence, event_type, entity_id, at, payload_hash, previous_hash)
        self._events.append(LedgerEvent(
            sequence, event_type, entity_id, at, payload, payload_hash, previous_hash, event_hash,
        ))

    @classmethod
    def rebuild(cls, events, expected_head=None):
        """Rebuild projections from a verified immutable event sequence."""
        events = tuple(events)
        verify_event_chain(events, expected_head)
        book = cls()
        for event in events:
            payload = event.payload
            if event.event_type == "reservation.created":
                if event.entity_id in book._reservations or not isinstance(payload, ReservationRequest):
                    raise LedgerIntegrityError("invalid reservation creation at event %d" % event.sequence)
                if (event.entity_id != payload.reservation_id or payload.schema_version != RESERVATION_SCHEMA
                        or payload.mode != RESEARCH_ONLY or _verified_decision(payload, event.at) is None):
                    raise LedgerIntegrityError("unverified reservation evidence")
                book._reservations[event.entity_id] = {
                    "request": payload, "digest": _canonical_hash(payload), "status": "RESERVED",
                }
            elif event.event_type in {"reservation.expired", "reservation.released"}:
                state = book._reservations.get(event.entity_id)
                if (not state or state["status"] in {"EXPIRED", "RELEASED"}
                        or payload != state["request"]):
                    raise LedgerIntegrityError("invalid reservation terminal event %d" % event.sequence)
                state["status"] = "EXPIRED" if event.event_type.endswith("expired") else "RELEASED"
            elif event.event_type == "authorization.issued":
                if (not isinstance(payload, ResearchAuthorization)
                        or payload.authorization_id in book._authorizations
                        or payload.reservation_id not in book._reservations
                        or book._reservations[payload.reservation_id]["status"] != "RESERVED"
                        or payload.order_intent_hash != book._reservations[payload.reservation_id]["request"].order_intent_hash
                        or payload.decision_hash != book._reservations[payload.reservation_id]["request"].decision_hash):
                    raise LedgerIntegrityError("invalid authorization issue at event %d" % event.sequence)
                request = book._reservations[payload.reservation_id]["request"]
                decision = _verified_decision(request, event.at)
                if (decision is None or payload.issued_at != event.at
                        or not event.at < payload.expires_at <= min(request.expires_at, decision.expires_at)):
                    raise LedgerIntegrityError("authorization outside gateway decision window")
                book._authorizations[payload.authorization_id] = {
                    "token": payload, "used": False, "expired": False,
                }
                book._authorization_by_reservation[payload.reservation_id] = payload.authorization_id
                book._reservations[payload.reservation_id]["status"] = "AUTHORIZED"
            elif event.event_type == "authorization.expired":
                state = book._authorizations.get(event.entity_id)
                if not state or state["used"] or state["expired"] or payload != state["token"]:
                    raise LedgerIntegrityError("invalid authorization expiry at event %d" % event.sequence)
                state["expired"] = True
            elif event.event_type == "authorization.consumed":
                state = book._authorizations.get(event.entity_id)
                reservation = book._reservations.get(getattr(payload, "reservation_id", None))
                if (not isinstance(payload, ResearchAuthorization) or not state
                        or payload != state["token"] or state["used"] or state["expired"] or not reservation
                        or not payload.issued_at <= event.at < payload.expires_at
                        or reservation["status"] != "AUTHORIZED"):
                    raise LedgerIntegrityError("invalid authorization consumption at event %d" % event.sequence)
                state["used"] = True
                reservation["status"] = "CONSUMED"
            else:
                raise LedgerIntegrityError("unknown event type %s" % event.event_type)
        book._events = list(events)
        return book

    def _expire(self, now):
        for reservation_id, state in self._reservations.items():
            if state["status"] in {"RESERVED", "AUTHORIZED"} and state["request"].expires_at <= now:
                state["status"] = "EXPIRED"
                self._append("reservation.expired", reservation_id, now, state["request"])
        for authorization_id, state in self._authorizations.items():
            if not state["used"] and not state["expired"] and state["token"].expires_at <= now:
                state["expired"] = True
                self._append("authorization.expired", authorization_id, now, state["token"])

    def _totals(self):
        active = [state["request"] for state in self._reservations.values()
                  if state["status"] in {"RESERVED", "AUTHORIZED", "CONSUMED"}]
        return (round(sum(item.risk_amount for item in active), 10),
                round(sum(item.cash_amount for item in active), 10))

    def _result(self, outcome, reason, reservation_id=None, authorization=None):
        risk, cash = self._totals()
        return Result(outcome, reason, reservation_id, risk, cash, authorization)

    def reserve(self, portfolio, request, now, portfolio_ttl_seconds=30):
        now = _utc(now)
        with self._lock:
            if now is None:
                return self._result(Outcome.BLOCK, Reason.TIMESTAMP_INVALID, request.reservation_id)
            self._expire(now)
            if request.schema_version != RESERVATION_SCHEMA or portfolio.schema_version != PORTFOLIO_SCHEMA:
                return self._result(Outcome.BLOCK, Reason.SCHEMA_INVALID, request.reservation_id)
            if request.mode != RESEARCH_ONLY:
                return self._result(Outcome.BLOCK, Reason.MODE_NOT_ALLOWED, request.reservation_id)
            if request.decision_verdict != "PASS_RESEARCH":
                return self._result(Outcome.BLOCK, Reason.DECISION_NOT_PASS, request.reservation_id)
            if not all(str(value).strip() for value in (
                    request.reservation_id, request.decision_hash, request.order_intent_hash,
                    request.portfolio_snapshot_id, portfolio.snapshot_id, portfolio.account_id)):
                return self._result(Outcome.BLOCK, Reason.SCHEMA_INVALID, request.reservation_id)
            if request.portfolio_snapshot_id != portfolio.snapshot_id:
                return self._result(Outcome.BLOCK, Reason.PORTFOLIO_MISMATCH, request.reservation_id)
            if not portfolio.reconciled:
                return self._result(Outcome.BLOCK, Reason.PORTFOLIO_UNRECONCILED, request.reservation_id)
            if not (_finite(portfolio.cash) and _finite(portfolio.daily_loss)
                    and _finite(portfolio.daily_risk_limit, strict=True)
                    and _finite(portfolio.reserved_cash) and _finite(portfolio.reserved_risk)
                    and _finite(request.risk_amount, strict=True) and _finite(request.cash_amount)
                    and _finite(portfolio_ttl_seconds, strict=True)):
                return self._result(Outcome.BLOCK, Reason.NUMERIC_INVALID, request.reservation_id)
            consistent, portfolio_reason = _portfolio_consistent(portfolio)
            if not consistent:
                return self._result(Outcome.BLOCK, portfolio_reason, request.reservation_id)

            as_of = _utc(portfolio.as_of)
            issued_at = _utc(request.issued_at)
            expires_at = _utc(request.expires_at)
            if as_of is None or issued_at is None or expires_at is None:
                return self._result(Outcome.BLOCK, Reason.TIMESTAMP_INVALID, request.reservation_id)
            if as_of > now or issued_at > now or issued_at >= expires_at:
                return self._result(Outcome.BLOCK, Reason.TIMESTAMP_INVALID, request.reservation_id)
            if (now - as_of).total_seconds() > float(portfolio_ttl_seconds):
                return self._result(Outcome.BLOCK, Reason.PORTFOLIO_STALE, request.reservation_id)
            if expires_at <= now:
                return self._result(Outcome.BLOCK, Reason.REQUEST_EXPIRED, request.reservation_id)

            if _verified_decision(request, now) is None:
                return self._result(Outcome.BLOCK, Reason.DECISION_NOT_PASS, request.reservation_id)
            digest = _canonical_hash(request)
            existing = self._reservations.get(request.reservation_id)
            if existing:
                if existing["digest"] != digest:
                    return self._result(Outcome.BLOCK, Reason.IDEMPOTENCY_CONFLICT, request.reservation_id)
                if existing["status"] in {"EXPIRED", "RELEASED"}:
                    return self._result(Outcome.BLOCK, Reason.RESERVATION_TERMINAL, request.reservation_id)
                return self._result(Outcome.IDEMPOTENT, Reason.OK_IDEMPOTENT, request.reservation_id)

            active_risk, active_cash = self._totals()
            if (portfolio.daily_loss + portfolio.reserved_risk + active_risk + request.risk_amount
                    > portfolio.daily_risk_limit):
                return self._result(Outcome.NO_TRADE, Reason.RISK_LIMIT, request.reservation_id)
            if portfolio.reserved_cash + active_cash + request.cash_amount > portfolio.cash:
                return self._result(Outcome.NO_TRADE, Reason.CASH_LIMIT, request.reservation_id)

            self._reservations[request.reservation_id] = {
                "request": request, "digest": digest, "status": "RESERVED",
            }
            self._append("reservation.created", request.reservation_id, now, request)
            return self._result(Outcome.RESERVED_RESEARCH, Reason.OK_RESERVED, request.reservation_id)

    def issue_authorization(self, reservation_id, authorization_id, nonce, now, ttl_seconds=15):
        now = _utc(now)
        with self._lock:
            if now is None or not _finite(ttl_seconds, strict=True):
                return self._result(Outcome.BLOCK, Reason.TIMESTAMP_INVALID, reservation_id)
            self._expire(now)
            state = self._reservations.get(reservation_id)
            if not state:
                return self._result(Outcome.BLOCK, Reason.RESERVATION_NOT_FOUND, reservation_id)
            if state["status"] not in {"RESERVED", "AUTHORIZED"}:
                return self._result(Outcome.BLOCK, Reason.RESERVATION_TERMINAL, reservation_id)
            if not authorization_id or not nonce:
                return self._result(Outcome.BLOCK, Reason.SCHEMA_INVALID, reservation_id)

            request = state["request"]
            decision = _verified_decision(request, now)
            if decision is None:
                return self._result(Outcome.BLOCK, Reason.DECISION_NOT_PASS, reservation_id)
            expires_at = min(request.expires_at, decision.expires_at,
                             now + datetime.timedelta(seconds=min(float(ttl_seconds), 10)))
            token = ResearchAuthorization(
                AUTHORIZATION_SCHEMA, authorization_id, reservation_id, nonce,
                request.order_intent_hash, request.decision_hash, now, expires_at,
            )
            existing_id = self._authorization_by_reservation.get(reservation_id)
            if existing_id:
                existing = self._authorizations[existing_id]["token"]
                if existing == token:
                    return self._result(Outcome.IDEMPOTENT, Reason.OK_IDEMPOTENT,
                                        reservation_id, existing)
                return self._result(Outcome.BLOCK, Reason.AUTHORIZATION_CONFLICT, reservation_id)
            if authorization_id in self._authorizations:
                return self._result(Outcome.BLOCK, Reason.AUTHORIZATION_CONFLICT, reservation_id)

            self._authorizations[authorization_id] = {"token": token, "used": False, "expired": False}
            self._authorization_by_reservation[reservation_id] = authorization_id
            state["status"] = "AUTHORIZED"
            self._append("authorization.issued", authorization_id, now, token)
            return self._result(Outcome.AUTHORIZED_RESEARCH, Reason.OK_AUTHORIZED,
                                reservation_id, token)

    def consume_authorization(self, token, order_intent_hash, now):
        now = _utc(now)
        with self._lock:
            reservation_id = getattr(token, "reservation_id", None)
            if now is None:
                return self._result(Outcome.BLOCK, Reason.TIMESTAMP_INVALID, reservation_id)
            self._expire(now)
            state = self._authorizations.get(getattr(token, "authorization_id", None))
            if not state:
                return self._result(Outcome.BLOCK, Reason.RESERVATION_NOT_FOUND, reservation_id)
            if state["token"] != token or token.order_intent_hash != order_intent_hash:
                return self._result(Outcome.BLOCK, Reason.AUTHORIZATION_MISMATCH, reservation_id)
            if state["expired"] or not token.issued_at <= now < token.expires_at:
                return self._result(Outcome.BLOCK, Reason.AUTHORIZATION_EXPIRED, reservation_id)
            if state["used"]:
                return self._result(Outcome.BLOCK, Reason.AUTHORIZATION_REPLAY, reservation_id)

            reservation = self._reservations.get(token.reservation_id)
            if not reservation or reservation["status"] != "AUTHORIZED":
                return self._result(Outcome.BLOCK, Reason.RESERVATION_TERMINAL, reservation_id)
            state["used"] = True
            reservation["status"] = "CONSUMED"
            self._append("authorization.consumed", token.authorization_id, now, token)
            return self._result(Outcome.CONSUMED_RESEARCH, Reason.OK_CONSUMED,
                                reservation_id, token)

    def release(self, reservation_id, now):
        now = _utc(now)
        with self._lock:
            if now is None:
                return self._result(Outcome.BLOCK, Reason.TIMESTAMP_INVALID, reservation_id)
            self._expire(now)
            state = self._reservations.get(reservation_id)
            if not state:
                return self._result(Outcome.BLOCK, Reason.RESERVATION_NOT_FOUND, reservation_id)
            if state["status"] in {"EXPIRED", "RELEASED"}:
                return self._result(Outcome.BLOCK, Reason.RESERVATION_TERMINAL, reservation_id)
            state["status"] = "RELEASED"
            self._append("reservation.released", reservation_id, now, state["request"])
            return self._result(Outcome.RELEASED, Reason.OK_RELEASED, reservation_id)


SQLITE_STORE_SCHEMA = "qie.reservation-store.sqlite.v1"
SQLITE_MIGRATION_1 = (
    "CREATE TABLE IF NOT EXISTS reservation_meta ("
    "key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS reservation_events ("
    "sequence INTEGER PRIMARY KEY, "
    "event_type TEXT NOT NULL, "
    "entity_id TEXT NOT NULL, "
    "at TEXT NOT NULL, "
    "payload_type TEXT NOT NULL, "
    "payload_json TEXT NOT NULL, "
    "payload_hash TEXT NOT NULL, "
    "previous_hash TEXT NOT NULL, "
    "event_hash TEXT NOT NULL UNIQUE)",
)
SQLITE_MIGRATION_1_CHECKSUM = hashlib.sha256(
    "\n".join(SQLITE_MIGRATION_1).encode("utf-8")
).hexdigest()


def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _payload_from_json(payload_type, payload_json):
    try:
        value = json.loads(payload_json)
        if payload_type == "ReservationRequest":
            value["issued_at"] = datetime.datetime.fromisoformat(value["issued_at"])
            value["expires_at"] = datetime.datetime.fromisoformat(value["expires_at"])
            snapshot = value["snapshot"]
            quote = snapshot["quote"]
            for field in ("event_time", "received_time"):
                quote[field] = datetime.datetime.fromisoformat(quote[field])
            snapshot["quote"] = gateway.QuoteSnapshot(**quote)
            snapshot["now"] = datetime.datetime.fromisoformat(snapshot["now"])
            value["snapshot"] = gateway.RiskSnapshot(**snapshot)
            payload = ReservationRequest(**value)
        elif payload_type == "ResearchAuthorization":
            value["issued_at"] = datetime.datetime.fromisoformat(value["issued_at"])
            value["expires_at"] = datetime.datetime.fromisoformat(value["expires_at"])
            payload = ResearchAuthorization(**value)
        else:
            raise LedgerIntegrityError("unknown persisted payload type %s" % payload_type)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LedgerIntegrityError("invalid persisted event payload") from exc
    if _utc(payload.issued_at) is None or _utc(payload.expires_at) is None:
        raise LedgerIntegrityError("persisted payload timestamp is not timezone-aware")
    return payload


class SQLiteReservationStore:
    """Local durable adapter using short SQLite WAL write transactions.

    Every operation obtains ``BEGIN IMMEDIATE``, rebuilds and verifies the
    ledger inside that transaction, applies the reference state machine, then
    commits all new events and the chain head together. This favors a small,
    auditable local design over throughput. The database must stay on a local
    filesystem; a future VPS adapter can preserve the same protocol.
    """

    def __init__(self, path, timeout_seconds=5.0):
        if not path or path == ":memory:":
            raise ValueError("SQLiteReservationStore requires a durable file path")
        if not _finite(timeout_seconds, strict=True):
            raise ValueError("timeout_seconds must be finite and positive")
        self.path = os.path.abspath(os.fspath(path))
        self.timeout_seconds = float(timeout_seconds)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(
            self.path,
            timeout=self.timeout_seconds,
            isolation_level=None,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=%d" % int(self.timeout_seconds * 1000))
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self):
        connection = self._connect()
        try:
            mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise StorageUnavailableError("SQLite WAL mode is required")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS reservation_migrations ("
                "version INTEGER PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            future = connection.execute(
                "SELECT MAX(version) FROM reservation_migrations"
            ).fetchone()[0]
            if future is not None and future > 1:
                raise LedgerIntegrityError("reservation store was created by a newer schema")
            migration = connection.execute(
                "SELECT checksum FROM reservation_migrations WHERE version=1"
            ).fetchone()
            if migration is not None and migration[0] != SQLITE_MIGRATION_1_CHECKSUM:
                raise LedgerIntegrityError("reservation migration checksum mismatch")
            for statement in SQLITE_MIGRATION_1:
                connection.execute(statement)
            if migration is None:
                connection.execute(
                    "INSERT INTO reservation_migrations(version,checksum,applied_at) VALUES(1,?,?)",
                    (
                        SQLITE_MIGRATION_1_CHECKSUM,
                        datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    ),
                )
            schema = connection.execute(
                "SELECT value FROM reservation_meta WHERE key='schema_version'"
            ).fetchone()
            if schema is None:
                connection.execute(
                    "INSERT INTO reservation_meta(key,value) VALUES('schema_version',?)",
                    (SQLITE_STORE_SCHEMA,),
                )
            elif schema[0] != SQLITE_STORE_SCHEMA:
                raise LedgerIntegrityError("unsupported reservation store schema")
            connection.execute(
                "INSERT OR IGNORE INTO reservation_meta(key,value) VALUES('chain_head',?)",
                (ZERO_HASH,),
            )
            connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise StorageUnavailableError("unable to initialize SQLite reservation store") from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    @staticmethod
    def _load_verified(connection):
        head_row = connection.execute(
            "SELECT value FROM reservation_meta WHERE key='chain_head'"
        ).fetchone()
        if head_row is None:
            raise LedgerIntegrityError("reservation chain head is missing")
        rows = connection.execute(
            "SELECT sequence,event_type,entity_id,at,payload_type,payload_json,"
            "payload_hash,previous_hash,event_hash FROM reservation_events ORDER BY sequence"
        ).fetchall()
        events = []
        for row in rows:
            try:
                at = datetime.datetime.fromisoformat(row["at"])
            except (TypeError, ValueError) as exc:
                raise LedgerIntegrityError("invalid persisted event timestamp") from exc
            events.append(LedgerEvent(
                row["sequence"],
                row["event_type"],
                row["entity_id"],
                at,
                _payload_from_json(row["payload_type"], row["payload_json"]),
                row["payload_hash"],
                row["previous_hash"],
                row["event_hash"],
            ))
        events = tuple(events)
        verify_event_chain(events, head_row[0])
        return events, head_row[0]

    def _persist_new_events(self, connection, all_events, prior_count):
        for event in all_events[prior_count:]:
            payload_type = type(event.payload).__name__
            if payload_type not in {"ReservationRequest", "ResearchAuthorization"}:
                raise LedgerIntegrityError("unsupported event payload type")
            connection.execute(
                "INSERT INTO reservation_events("
                "sequence,event_type,entity_id,at,payload_type,payload_json,"
                "payload_hash,previous_hash,event_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    event.sequence,
                    event.event_type,
                    event.entity_id,
                    event.at.isoformat(),
                    payload_type,
                    _canonical_json(event.payload),
                    event.payload_hash,
                    event.previous_hash,
                    event.event_hash,
                ),
            )
        head = all_events[-1].event_hash if all_events else ZERO_HASH
        connection.execute(
            "UPDATE reservation_meta SET value=? WHERE key='chain_head'",
            (head,),
        )

    def _transact(self, operation, *args, **kwargs):
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            events, head = self._load_verified(connection)
            book = ReservationBook.rebuild(events, head)
            result = getattr(book, operation)(*args, **kwargs)
            current_events = book.events()
            self._persist_new_events(connection, current_events, len(events))
            connection.execute("COMMIT")
            return result
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise StorageUnavailableError(
                "SQLite reservation transaction did not commit"
            ) from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def reserve(self, portfolio, request, now, portfolio_ttl_seconds=30):
        return self._transact(
            "reserve", portfolio, request, now, portfolio_ttl_seconds,
        )

    def issue_authorization(self, reservation_id, authorization_id, nonce, now, ttl_seconds=15):
        return self._transact(
            "issue_authorization", reservation_id, authorization_id, nonce, now, ttl_seconds,
        )

    def consume_authorization(self, token, order_intent_hash, now):
        return self._transact("consume_authorization", token, order_intent_hash, now)

    def release(self, reservation_id, now):
        return self._transact("release", reservation_id, now)

    def events(self):
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            events, unused_head = self._load_verified(connection)
            connection.execute("COMMIT")
            return events
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise StorageUnavailableError("unable to read SQLite reservation store") from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def head_hash(self):
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            unused_events, head = self._load_verified(connection)
            connection.execute("COMMIT")
            return head
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise StorageUnavailableError("unable to read SQLite reservation head") from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def integrity_check(self):
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            sqlite_result = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if sqlite_result != "ok":
                raise LedgerIntegrityError("SQLite integrity check failed: %s" % sqlite_result)
            events, head = self._load_verified(connection)
            verify_event_chain(events, head)
            connection.execute("COMMIT")
            return True
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise StorageUnavailableError("unable to verify SQLite reservation store") from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    @staticmethod
    def _inspect_database_file(path):
        connection = sqlite3.connect(os.path.abspath(os.fspath(path)), isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("BEGIN")
            sqlite_result = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if sqlite_result != "ok":
                raise LedgerIntegrityError("SQLite integrity check failed: %s" % sqlite_result)
            schema = connection.execute(
                "SELECT value FROM reservation_meta WHERE key='schema_version'"
            ).fetchone()
            migration = connection.execute(
                "SELECT checksum FROM reservation_migrations WHERE version=1"
            ).fetchone()
            if schema is None or schema[0] != SQLITE_STORE_SCHEMA:
                raise LedgerIntegrityError("backup reservation schema mismatch")
            if migration is None or migration[0] != SQLITE_MIGRATION_1_CHECKSUM:
                raise LedgerIntegrityError("backup migration checksum mismatch")
            events, head = SQLiteReservationStore._load_verified(connection)
            connection.execute("COMMIT")
            return {
                "schema_version": schema[0],
                "migration_1_checksum": migration[0],
                "event_count": len(events),
                "head_hash": head,
            }
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise StorageUnavailableError("unable to inspect SQLite backup") from exc
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def create_backup(self, directory):
        """Create and verify a consistent database backup plus JSON manifest."""
        directory = os.path.abspath(os.fspath(directory))
        os.makedirs(directory, exist_ok=True)
        created_at = datetime.datetime.now(datetime.timezone.utc)
        stem = "qie-reservations-%s" % created_at.strftime("%Y%m%dT%H%M%S%fZ")
        backup_path = os.path.join(directory, stem + ".sqlite")
        manifest_path = backup_path + ".manifest.json"
        file_descriptor, temporary_path = tempfile.mkstemp(
            prefix=".qie-backup-", suffix=".sqlite.tmp", dir=directory,
        )
        os.close(file_descriptor)
        source = None
        destination = None
        backup_created = False
        manifest_created = False
        try:
            self.integrity_check()
            source = self._connect()
            destination = sqlite3.connect(temporary_path)
            source.backup(destination)
            destination.commit()
            destination.close()
            destination = None
            source.close()
            source = None
            os.link(temporary_path, backup_path)
            backup_created = True
            os.unlink(temporary_path)
            inspection = self._inspect_database_file(backup_path)
            manifest = {
                "format": "qie.reservation-backup.v1",
                "created_at": created_at.isoformat(),
                "database_file": os.path.basename(backup_path),
                "database_sha256": _file_sha256(backup_path),
                **inspection,
            }
            descriptor, temporary_manifest = tempfile.mkstemp(
                prefix=".qie-manifest-", suffix=".json.tmp", dir=directory,
            )
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
                    output.write(_canonical_json(manifest) + "\n")
                    output.flush()
                    os.fsync(output.fileno())
                os.link(temporary_manifest, manifest_path)
                manifest_created = True
                os.unlink(temporary_manifest)
            except Exception:
                if os.path.exists(temporary_manifest):
                    os.unlink(temporary_manifest)
                raise
            self.verify_backup(backup_path, manifest_path)
            return {
                "database_path": backup_path,
                "manifest_path": manifest_path,
                **manifest,
            }
        except Exception:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)
            if backup_created and os.path.exists(backup_path):
                os.unlink(backup_path)
            if manifest_created and os.path.exists(manifest_path):
                os.unlink(manifest_path)
            raise
        finally:
            if destination is not None:
                destination.close()
            if source is not None:
                source.close()

    @staticmethod
    def verify_backup(backup_path, manifest_path):
        backup_path = os.path.abspath(os.fspath(backup_path))
        manifest_path = os.path.abspath(os.fspath(manifest_path))
        try:
            with open(manifest_path, "r", encoding="utf-8") as source:
                manifest = json.load(source)
        except (OSError, json.JSONDecodeError) as exc:
            raise LedgerIntegrityError("reservation backup manifest is unreadable") from exc
        required = {
            "format", "created_at", "database_file", "database_sha256",
            "schema_version", "migration_1_checksum", "event_count", "head_hash",
        }
        if set(manifest) != required or manifest["format"] != "qie.reservation-backup.v1":
            raise LedgerIntegrityError("reservation backup manifest schema mismatch")
        if manifest["database_file"] != os.path.basename(backup_path):
            raise LedgerIntegrityError("reservation backup filename mismatch")
        if _file_sha256(backup_path) != manifest["database_sha256"]:
            raise LedgerIntegrityError("reservation backup file hash mismatch")
        inspection = SQLiteReservationStore._inspect_database_file(backup_path)
        for key in ("schema_version", "migration_1_checksum", "event_count", "head_hash"):
            if inspection[key] != manifest[key]:
                raise LedgerIntegrityError("reservation backup %s mismatch" % key)
        return True

    @classmethod
    def restore_backup(cls, backup_path, manifest_path, target_path, timeout_seconds=5.0):
        """Restore a verified backup to a new path; never replace an active DB."""
        backup_path = os.path.abspath(os.fspath(backup_path))
        target_path = os.path.abspath(os.fspath(target_path))
        if os.path.exists(target_path):
            raise FileExistsError("restore target already exists")
        cls.verify_backup(backup_path, manifest_path)
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=".qie-restore-", suffix=".sqlite.tmp",
            dir=os.path.dirname(target_path),
        )
        os.close(descriptor)
        target_created = False
        try:
            shutil.copyfile(backup_path, temporary_path)
            os.link(temporary_path, target_path)
            target_created = True
            os.unlink(temporary_path)
            restored = cls(target_path, timeout_seconds=timeout_seconds)
            restored.integrity_check()
            return {
                "database_path": target_path,
                "head_hash": restored.head_hash(),
                "event_count": len(restored.events()),
            }
        except Exception:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)
            if target_created and os.path.exists(target_path):
                os.unlink(target_path)
            raise

    def close(self):
        """Compatibility hook; operations use short-lived connections."""
        return None
