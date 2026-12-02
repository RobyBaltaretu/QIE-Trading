#!/usr/bin/env python3
"""Strict Alpaca calendar adapter producing a hash-bound XNYS snapshot."""

import datetime
import hashlib


class AlpacaCalendarError(ValueError):
    pass


def _utc(value):
    if (not isinstance(value, datetime.datetime) or value.tzinfo is None
            or value.utcoffset() is None):
        return None
    return value.astimezone(datetime.timezone.utc)


def _local_timestamp(day, value):
    if not isinstance(value, str):
        raise AlpacaCalendarError("calendar time is invalid")
    try:
        parsed = datetime.time.fromisoformat(value)
    except ValueError as exc:
        raise AlpacaCalendarError("calendar time is invalid") from exc
    if parsed.tzinfo is not None:
        raise AlpacaCalendarError("calendar time must be an exchange wall time")
    march = datetime.date(day.year, 3, 1)
    dst_start = march + datetime.timedelta(days=(6 - march.weekday()) % 7 + 7)
    november = datetime.date(day.year, 11, 1)
    dst_end = november + datetime.timedelta(days=(6 - november.weekday()) % 7)
    offset = -4 if dst_start <= day < dst_end else -5
    local_zone = datetime.timezone(datetime.timedelta(hours=offset))
    return datetime.datetime.combine(day, parsed, local_zone).astimezone(
        datetime.timezone.utc,
    )


def parse_snapshot(payload, response_hash, retrieved_at, market_clock_module):
    retrieved_at = _utc(retrieved_at)
    if (retrieved_at is None or not isinstance(payload, list)
            or not isinstance(response_hash, str) or len(response_hash) != 64):
        raise AlpacaCalendarError("calendar response provenance is invalid")
    try:
        int(response_hash, 16)
    except ValueError as exc:
        raise AlpacaCalendarError("calendar response hash is invalid") from exc
    sessions = []
    seen = set()
    allowed_fields = {"date", "open", "close", "session_open", "session_close",
                      "settlement_date"}
    for row in payload:
        if (not isinstance(row, dict)
                or not {"date", "open", "close"}.issubset(row)
                or not set(row).issubset(allowed_fields)):
            raise AlpacaCalendarError("calendar row shape is invalid")
        try:
            day = datetime.date.fromisoformat(row["date"])
        except (TypeError, ValueError) as exc:
            raise AlpacaCalendarError("calendar date is invalid") from exc
        if day in seen:
            raise AlpacaCalendarError("calendar date is duplicated")
        opened = _local_timestamp(day, row["open"])
        closed = _local_timestamp(day, row["close"])
        try:
            close_wall_time = datetime.time.fromisoformat(row["close"])
        except ValueError as exc:
            raise AlpacaCalendarError("calendar close time is invalid") from exc
        sessions.append(market_clock_module.SessionRecord(
            "XNYS", day.isoformat(), opened, closed,
            close_wall_time < datetime.time(16),
        ))
        seen.add(day)
    if not sessions:
        raise AlpacaCalendarError("calendar response is empty")
    sessions.sort(key=lambda item: item.open_at)
    calendar_id = "alpaca-xnys-" + hashlib.sha256(
        (response_hash + retrieved_at.isoformat()).encode("utf-8"),
    ).hexdigest()[:24]
    return market_clock_module.build_calendar_snapshot(
        calendar_id, retrieved_at, "ALPACA_TRADING_CALENDAR",
        "v2", response_hash, tuple(sessions),
    )
