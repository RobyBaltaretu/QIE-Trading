#!/usr/bin/env python3
"""Exchange-session and real-time stream contracts for QIE research."""

import datetime
import hashlib
import json
from enum import Enum
from typing import NamedTuple


CALENDAR_SCHEMA = "qie.market-calendar.v1"
STREAM_SCHEMA = "qie.stream-batch.v1"
UTC = datetime.timezone.utc


class ClockError(ValueError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class ClockReason(str, Enum):
    SCHEMA_INVALID = "SCHEMA_INVALID"
    HASH_MISMATCH = "HASH_MISMATCH"
    SESSION_INVALID = "SESSION_INVALID"
    SESSION_UNKNOWN = "SESSION_UNKNOWN"
    OUTSIDE_REGULAR_HOURS = "OUTSIDE_REGULAR_HOURS"
    STREAM_REORDERED = "STREAM_REORDERED"
    STREAM_DUPLICATE = "STREAM_DUPLICATE"
    STREAM_STALE = "STREAM_STALE"
    FUTURE_DATA = "FUTURE_DATA"
    SYMBOL_NOT_SELECTED = "SYMBOL_NOT_SELECTED"
    FEED_NOT_ALLOWED = "FEED_NOT_ALLOWED"


class MarketPhase(str, Enum):
    CLOSED = "CLOSED"
    PRE = "PRE"
    REGULAR = "REGULAR"
    POST = "POST"


class SessionRecord(NamedTuple):
    exchange: str
    session_date: str
    open_at: datetime.datetime
    close_at: datetime.datetime
    early_close: bool


class CalendarSnapshot(NamedTuple):
    schema_version: str
    calendar_id: str
    generated_at: datetime.datetime
    source_name: str
    source_version: str
    source_hash: str
    sessions: tuple
    sessions_hash: str


class StreamEvent(NamedTuple):
    sequence: int
    symbol: str
    feed: str
    event_at: datetime.datetime
    available_at: datetime.datetime
    received_at: datetime.datetime
    payload_hash: str


class StreamBatch(NamedTuple):
    schema_version: str
    batch_id: str
    decision_at: datetime.datetime
    feed: str
    selected_symbols: tuple
    events: tuple
    events_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(UTC)


def _nth_weekday(year, month, weekday, occurrence):
    first = datetime.date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + datetime.timedelta(days=offset + 7 * (occurrence - 1))


def _new_york_local(moment):
    """Return naive New York wall time under the post-2007 US DST rule."""
    moment = _utc(moment)
    if moment is None or moment.year < 2007:
        raise ClockError(ClockReason.SCHEMA_INVALID, "New York DST conversion requires year 2007+")
    dst_start_date = _nth_weekday(moment.year, 3, 6, 2)
    dst_end_date = _nth_weekday(moment.year, 11, 6, 1)
    dst_start = datetime.datetime.combine(dst_start_date, datetime.time(7), tzinfo=UTC)
    dst_end = datetime.datetime.combine(dst_end_date, datetime.time(6), tzinfo=UTC)
    offset_hours = -4 if dst_start <= moment < dst_end else -5
    return (moment + datetime.timedelta(hours=offset_hours)).replace(tzinfo=None)


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def canonical_hash(value):
    encoded = json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def build_calendar_snapshot(calendar_id, generated_at, source_name, source_version,
                            source_hash, sessions):
    generated_at = _utc(generated_at)
    sessions = tuple(sessions)
    if (generated_at is None or not str(calendar_id).strip()
            or not str(source_name).strip() or not str(source_version).strip()
            or not _is_hash(source_hash)):
        raise ClockError(ClockReason.SCHEMA_INVALID, "calendar provenance is invalid")
    previous_close = None
    dates = set()
    for session in sessions:
        if not isinstance(session, SessionRecord) or session.exchange != "XNYS":
            raise ClockError(ClockReason.SESSION_INVALID, "session identity is invalid")
        try:
            session_date = datetime.date.fromisoformat(session.session_date)
        except (TypeError, ValueError) as exc:
            raise ClockError(ClockReason.SESSION_INVALID, "session date is invalid") from exc
        opened, closed = _utc(session.open_at), _utc(session.close_at)
        if (opened is None or closed is None or opened >= closed
                or not isinstance(session.early_close, bool)):
            raise ClockError(ClockReason.SESSION_INVALID, "session timestamps are invalid")
        local_open, local_close = _new_york_local(opened), _new_york_local(closed)
        if (local_open.date() != session_date or local_close.date() != session_date
                or local_open.time() != datetime.time(9, 30)
                or (not session.early_close and local_close.time() != datetime.time(16, 0))
                or (session.early_close and local_close.time() >= datetime.time(16, 0))):
            raise ClockError(ClockReason.SESSION_INVALID, "session does not match XNYS regular hours")
        if session_date in dates or (previous_close is not None and opened <= previous_close):
            raise ClockError(ClockReason.SESSION_INVALID, "sessions overlap or are reordered")
        dates.add(session_date)
        previous_close = closed
    sessions_hash = canonical_hash(sessions)
    return CalendarSnapshot(
        CALENDAR_SCHEMA, str(calendar_id), generated_at, str(source_name),
        str(source_version), source_hash, sessions, sessions_hash,
    )


def validate_calendar(snapshot):
    if not isinstance(snapshot, CalendarSnapshot) or snapshot.schema_version != CALENDAR_SCHEMA:
        raise ClockError(ClockReason.SCHEMA_INVALID, "unsupported calendar snapshot")
    if snapshot.sessions_hash != canonical_hash(snapshot.sessions):
        raise ClockError(ClockReason.HASH_MISMATCH, "calendar sessions hash mismatch")
    build_calendar_snapshot(
        snapshot.calendar_id, snapshot.generated_at, snapshot.source_name,
        snapshot.source_version, snapshot.source_hash, snapshot.sessions,
    )
    return True


def market_phase(snapshot, moment):
    validate_calendar(snapshot)
    moment = _utc(moment)
    if moment is None:
        raise ClockError(ClockReason.SCHEMA_INVALID, "market phase moment is invalid")
    local_date = _new_york_local(moment).date().isoformat()
    matches = [session for session in snapshot.sessions if session.session_date == local_date]
    if not matches:
        return MarketPhase.CLOSED
    session = matches[0]
    opened, closed = _utc(session.open_at), _utc(session.close_at)
    if moment < opened:
        return MarketPhase.PRE
    if moment < closed:
        return MarketPhase.REGULAR
    return MarketPhase.POST


def require_regular_session(snapshot, start_at, end_at):
    start_at, end_at = _utc(start_at), _utc(end_at)
    if start_at is None or end_at is None or start_at >= end_at:
        raise ClockError(ClockReason.SCHEMA_INVALID, "bar interval is invalid")
    validate_calendar(snapshot)
    matches = [session for session in snapshot.sessions
               if session.session_date == _new_york_local(start_at).date().isoformat()]
    if not matches:
        raise ClockError(ClockReason.SESSION_UNKNOWN, "no exchange session for interval")
    opened, closed = _utc(matches[0].open_at), _utc(matches[0].close_at)
    if start_at < opened or end_at > closed:
        raise ClockError(ClockReason.OUTSIDE_REGULAR_HOURS, "interval is outside regular hours")
    return matches[0]


def build_stream_batch(batch_id, decision_at, feed, selected_symbols, events,
                       max_latency_seconds=5):
    decision_at = _utc(decision_at)
    selected = tuple(str(symbol).strip().upper() for symbol in selected_symbols)
    events = tuple(events)
    if (decision_at is None or not str(batch_id).strip() or feed != "IEX"
            or not isinstance(max_latency_seconds, (int, float))
            or isinstance(max_latency_seconds, bool) or max_latency_seconds <= 0
            or not selected or len(selected) != len(set(selected)) or len(selected) > 25):
        raise ClockError(ClockReason.SCHEMA_INVALID, "stream batch configuration is invalid")
    previous_sequence = None
    seen = set()
    for event in events:
        if (not isinstance(event, StreamEvent) or not isinstance(event.sequence, int)
                or isinstance(event.sequence, bool) or event.sequence < 0 or not _is_hash(event.payload_hash)):
            raise ClockError(ClockReason.SCHEMA_INVALID, "stream event is invalid")
        symbol = str(event.symbol).strip().upper()
        if symbol not in selected:
            raise ClockError(ClockReason.SYMBOL_NOT_SELECTED, "event symbol is outside universe")
        if event.feed != feed:
            raise ClockError(ClockReason.FEED_NOT_ALLOWED, "event feed is not allowed")
        event_at, available_at, received_at = map(
            _utc, (event.event_at, event.available_at, event.received_at),
        )
        if None in (event_at, available_at, received_at) or not event_at <= available_at <= received_at:
            raise ClockError(ClockReason.SCHEMA_INVALID, "stream timestamps are invalid")
        if available_at > decision_at or received_at > decision_at:
            raise ClockError(ClockReason.FUTURE_DATA, "event was unavailable at decision time")
        if ((received_at - available_at).total_seconds() > max_latency_seconds
                or (decision_at - received_at).total_seconds() > max_latency_seconds):
            raise ClockError(ClockReason.STREAM_STALE, "stream event exceeded latency budget")
        identity = (event.sequence, symbol, event.payload_hash)
        if identity in seen or (previous_sequence is not None and event.sequence == previous_sequence):
            raise ClockError(ClockReason.STREAM_DUPLICATE, "stream event is duplicated")
        if previous_sequence is not None and event.sequence < previous_sequence:
            raise ClockError(ClockReason.STREAM_REORDERED, "stream sequence is reordered")
        seen.add(identity)
        previous_sequence = event.sequence
    return StreamBatch(
        STREAM_SCHEMA, str(batch_id), decision_at, feed, selected, events,
        canonical_hash(events),
    )


def validate_stream_batch(batch, max_latency_seconds=5):
    if not isinstance(batch, StreamBatch) or batch.schema_version != STREAM_SCHEMA:
        raise ClockError(ClockReason.SCHEMA_INVALID, "unsupported stream batch")
    if batch.events_hash != canonical_hash(batch.events):
        raise ClockError(ClockReason.HASH_MISMATCH, "stream events hash mismatch")
    build_stream_batch(
        batch.batch_id, batch.decision_at, batch.feed, batch.selected_symbols,
        batch.events, max_latency_seconds,
    )
    return True
