#!/usr/bin/env python3
"""Hash-chained stream health, minute bars and repairable gap persistence."""

import datetime
import hashlib
import json
import sqlite3
from typing import NamedTuple


GENESIS = "0" * 64


class StreamHealthError(ValueError):
    pass


class Gap(NamedTuple):
    symbol: str
    first_minute: int
    last_minute: int


class Health(NamedTuple):
    status: str
    market_status: object
    trade_status: object
    open_gaps: tuple
    bar_count: int
    last_event_at: object
    head_hash: str


def _utc(value):
    if (not isinstance(value, datetime.datetime) or value.tzinfo is None
            or value.utcoffset() is None):
        return None
    return value.astimezone(datetime.timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def connect(path):
    connection = sqlite3.connect(path, timeout=5)
    connection.execute("PRAGMA busy_timeout=5000")
    if connection.execute("PRAGMA journal_mode").fetchone()[0].lower() != "wal":
        connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS stream_events(
          sequence INTEGER PRIMARY KEY AUTOINCREMENT,event_type TEXT NOT NULL,
          observed_at TEXT NOT NULL,payload_json TEXT NOT NULL,
          previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS minute_bars(
          symbol TEXT NOT NULL,minute INTEGER NOT NULL,source TEXT NOT NULL,
          bar_json TEXT NOT NULL,PRIMARY KEY(symbol,minute));
        CREATE TABLE IF NOT EXISTS stream_gaps(
          symbol TEXT NOT NULL,first_minute INTEGER NOT NULL,last_minute INTEGER NOT NULL,
          status TEXT NOT NULL,opened_at TEXT NOT NULL,closed_at TEXT,
          PRIMARY KEY(symbol,first_minute,last_minute));
    """)
    return connection


def _append(connection, event_type, observed_at, payload):
    observed_at = _utc(observed_at)
    if observed_at is None:
        raise StreamHealthError("stream event timestamp is invalid")
    payload_json = _canonical(payload)
    row = connection.execute(
        "SELECT event_hash FROM stream_events ORDER BY sequence DESC LIMIT 1",
    ).fetchone()
    previous = row[0] if row else GENESIS
    event_hash = hashlib.sha256(_canonical({
        "event_type": event_type, "observed_at": observed_at.isoformat(),
        "payload_json": payload_json, "previous_hash": previous,
    }).encode()).hexdigest()
    connection.execute(
        "INSERT INTO stream_events(event_type,observed_at,payload_json,previous_hash,event_hash) VALUES(?,?,?,?,?)",
        (event_type, observed_at.isoformat(), payload_json, previous, event_hash),
    )
    return event_hash


def record_component(connection, event_type, observed_at, details=None):
    allowed = {"MARKET_AUTHENTICATED", "MARKET_SUBSCRIBED", "MARKET_BAR_RECEIVED",
               "TRADE_AUTHENTICATED", "TRADE_LISTENING", "MARKET_FAILURE",
               "TRADE_FAILURE", "MARKET_STOPPED", "TRADE_STOPPED"}
    if event_type not in allowed:
        raise StreamHealthError("stream component event is invalid")
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        return _append(connection, event_type, observed_at, details or {})


def record_bar(connection, bar, received_at):
    received_at = _utc(received_at)
    timestamp = _utc(getattr(bar, "timestamp", None))
    symbol = str(getattr(bar, "symbol", "")).strip().upper()
    if (received_at is None or timestamp is None or not symbol
            or timestamp.second != 0 or timestamp.microsecond != 0):
        raise StreamHealthError("stream minute bar identity is invalid")
    minute = int(timestamp.timestamp() // 60)
    payload = {field: (getattr(bar, field).isoformat() if field == "timestamp"
                       else getattr(bar, field)) for field in bar._fields}
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        previous = connection.execute(
            "SELECT MAX(minute) FROM minute_bars WHERE symbol=? AND minute>=?",
            (symbol, minute - minute % 1440),
        ).fetchone()[0]
        if previous is not None and minute <= previous:
            raise StreamHealthError("stream minute bar is duplicate or reordered")
        connection.execute(
            "INSERT INTO minute_bars(symbol,minute,source,bar_json) VALUES(?,?,?,?)",
            (symbol, minute, "STREAM", _canonical(payload)),
        )
        if previous is not None and minute > previous + 1:
            connection.execute(
                "INSERT OR IGNORE INTO stream_gaps VALUES(?,?,?,?,?,NULL)",
                (symbol, previous + 1, minute - 1, "OPEN", received_at.isoformat()),
            )
        _append(connection, "MARKET_BAR", received_at,
                {"symbol": symbol, "minute": minute, "bar": payload})
    return open_gaps(connection, timestamp)


def open_gaps(connection, at):
    minute = int(_utc(at).timestamp() // 60)
    start = minute - minute % 1440
    return tuple(Gap(*row) for row in connection.execute(
        "SELECT symbol,first_minute,last_minute FROM stream_gaps "
        "WHERE status='OPEN' AND first_minute>=? AND first_minute<? ORDER BY symbol,first_minute",
        (start, start + 1440),
    ))


def all_open_gaps(connection, limit=100):
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 1000:
        raise StreamHealthError("gap recovery limit is invalid")
    return tuple(Gap(*row) for row in connection.execute(
        "SELECT symbol,first_minute,last_minute FROM stream_gaps "
        "WHERE status='OPEN' ORDER BY first_minute,symbol LIMIT ?", (limit,),
    ))


def gaps_closed(connection, gaps):
    for symbol, first, last in gaps:
        row = connection.execute(
            "SELECT status FROM stream_gaps WHERE symbol=? AND first_minute=? AND last_minute=?",
            (symbol, first, last),
        ).fetchone()
        if row is None or row[0] != "CLOSED":
            return False
    return True


def repair_gap(connection, gap, bars, repaired_at):
    if not isinstance(gap, Gap):
        raise StreamHealthError("gap identity is invalid")
    bars = tuple(bars)
    expected = list(range(gap.first_minute, gap.last_minute + 1))
    observed = [int(_utc(bar.timestamp).timestamp() // 60) for bar in bars]
    if observed != expected or any(bar.symbol != gap.symbol for bar in bars):
        raise StreamHealthError("repair bars do not exactly cover the gap")
    repaired_at = _utc(repaired_at)
    if repaired_at is None:
        raise StreamHealthError("gap repair timestamp is invalid")
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        repaired = []
        for bar, minute in zip(bars, observed):
            payload = {field: (getattr(bar, field).isoformat() if field == "timestamp"
                               else getattr(bar, field)) for field in bar._fields}
            connection.execute(
                "INSERT INTO minute_bars(symbol,minute,source,bar_json) VALUES(?,?,?,?)",
                (gap.symbol, minute, "HISTORICAL_REPAIR", _canonical(payload)),
            )
            repaired.append(payload)
        changed = connection.execute(
            "UPDATE stream_gaps SET status='CLOSED',closed_at=? WHERE symbol=? AND first_minute=? AND last_minute=? AND status='OPEN'",
            (repaired_at.isoformat(), gap.symbol, gap.first_minute, gap.last_minute),
        ).rowcount
        if changed != 1:
            raise StreamHealthError("open stream gap was not found")
        _append(connection, "GAP_REPAIRED", repaired_at,
                {"gap": gap._asdict(), "bars": repaired})


def _remaining_ranges(gap, covered_minutes):
    remaining = sorted(set(range(gap.first_minute, gap.last_minute + 1))
                       - set(covered_minutes))
    ranges = []
    for minute in remaining:
        if ranges and minute == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], minute)
        else:
            ranges.append((minute, minute))
    return tuple(Gap(gap.symbol, first, last) for first, last in ranges)


def repair_partial_gap(connection, gap, bars, repaired_at):
    """Recover available IEX bars while retaining exact unresolved subranges."""
    if not isinstance(gap, Gap):
        raise StreamHealthError("gap identity is invalid")
    bars = tuple(bars)
    timestamps = [_utc(getattr(bar, "timestamp", None)) for bar in bars]
    if any(value is None for value in timestamps):
        raise StreamHealthError("partial repair bar timestamps are invalid")
    minutes = [int(value.timestamp() // 60) for value in timestamps]
    expected = list(range(gap.first_minute, gap.last_minute + 1))
    if (not bars or minutes == expected or minutes != sorted(set(minutes))
            or any(minute not in expected or getattr(bar, "symbol", None) != gap.symbol
                   or timestamp.second != 0 or timestamp.microsecond != 0
                   for minute, bar, timestamp in zip(minutes, bars, timestamps))):
        raise StreamHealthError("partial repair bars are invalid")
    repaired_at = _utc(repaired_at)
    if repaired_at is None:
        raise StreamHealthError("gap repair timestamp is invalid")
    remaining = _remaining_ranges(gap, minutes)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT opened_at FROM stream_gaps WHERE symbol=? AND first_minute=? "
            "AND last_minute=? AND status='OPEN'",
            (gap.symbol, gap.first_minute, gap.last_minute)).fetchone()
        if row is None:
            raise StreamHealthError("open stream gap was not found")
        repaired = []
        for bar, minute in zip(bars, minutes):
            payload = {field: (getattr(bar, field).isoformat() if field == "timestamp"
                               else getattr(bar, field)) for field in bar._fields}
            connection.execute(
                "INSERT INTO minute_bars(symbol,minute,source,bar_json) VALUES(?,?,?,?)",
                (gap.symbol, minute, "HISTORICAL_REPAIR", _canonical(payload)))
            repaired.append(payload)
        connection.execute(
            "UPDATE stream_gaps SET status='SPLIT',closed_at=? WHERE symbol=? "
            "AND first_minute=? AND last_minute=? AND status='OPEN'",
            (repaired_at.isoformat(), gap.symbol, gap.first_minute, gap.last_minute))
        for child in remaining:
            connection.execute(
                "INSERT INTO stream_gaps VALUES(?,?,?,?,?,NULL)",
                (child.symbol, child.first_minute, child.last_minute,
                 "OPEN", row[0]))
        _append(connection, "GAP_PARTIALLY_REPAIRED", repaired_at,
                {"gap": gap._asdict(), "bars": repaired,
                 "remaining": [child._asdict() for child in remaining]})
    return remaining


def verify(connection):
    previous = GENESIS
    count = 0
    expected_bars = {}
    expected_gaps = {}
    last_seen = {}
    for event_type, observed_at, payload_json, stored_previous, event_hash in connection.execute(
            "SELECT event_type,observed_at,payload_json,previous_hash,event_hash "
            "FROM stream_events ORDER BY sequence"):
        expected = hashlib.sha256(_canonical({
            "event_type": event_type, "observed_at": observed_at,
            "payload_json": payload_json, "previous_hash": previous,
        }).encode()).hexdigest()
        if stored_previous != previous or event_hash != expected:
            raise StreamHealthError("stream event chain integrity check failed")
        payload = json.loads(payload_json)
        if event_type == "MARKET_BAR":
            symbol, minute = payload["symbol"], payload["minute"]
            day = (symbol, minute // 1440)
            last = last_seen.get(day)
            if last is not None and minute > last + 1:
                expected_gaps[(symbol, last + 1, minute - 1)] = ("OPEN", observed_at, None)
            last_seen[day] = minute
            expected_bars[(symbol, minute)] = ("STREAM", _canonical(payload["bar"]))
        elif event_type == "GAP_REPAIRED":
            gap = Gap(**payload["gap"])
            status, opened_at, unused_closed = expected_gaps[gap]
            if status != "OPEN":
                raise StreamHealthError("stream gap was repaired more than once")
            expected_gaps[gap] = ("CLOSED", opened_at, observed_at)
            for minute, bar in zip(range(gap.first_minute, gap.last_minute + 1), payload["bars"]):
                expected_bars[(gap.symbol, minute)] = ("HISTORICAL_REPAIR", _canonical(bar))
        elif event_type == "GAP_PARTIALLY_REPAIRED":
            gap = Gap(**payload["gap"])
            status, opened_at, unused_closed = expected_gaps[gap]
            if status != "OPEN":
                raise StreamHealthError("stream gap was split more than once")
            minutes = [int(datetime.datetime.fromisoformat(bar["timestamp"])
                           .timestamp() // 60) for bar in payload["bars"]]
            if (not minutes or minutes != sorted(set(minutes))
                    or any(minute < gap.first_minute or minute > gap.last_minute
                           for minute in minutes)):
                raise StreamHealthError("stream split bars are invalid")
            remaining = _remaining_ranges(gap, minutes)
            if payload["remaining"] != [child._asdict() for child in remaining]:
                raise StreamHealthError("stream split ranges are invalid")
            expected_gaps[gap] = ("SPLIT", opened_at, observed_at)
            for child in remaining:
                expected_gaps[child] = ("OPEN", opened_at, None)
            for minute, bar in zip(minutes, payload["bars"]):
                expected_bars[(gap.symbol, minute)] = ("HISTORICAL_REPAIR", _canonical(bar))
        previous = event_hash
        count += 1
    bars = {(symbol, minute): (source, bar) for symbol, minute, source, bar in connection.execute(
        "SELECT symbol,minute,source,bar_json FROM minute_bars",
    )}
    gaps = {
        (symbol, first, last): (status, opened, closed)
        for symbol, first, last, status, opened, closed in connection.execute(
            "SELECT symbol,first_minute,last_minute,status,opened_at,closed_at FROM stream_gaps",
        )
    }
    if bars != expected_bars or gaps != expected_gaps:
        raise StreamHealthError("stream health projection does not match the event ledger")
    return previous, count


def health(connection, now, maximum_age_seconds=90, symbols=()):
    now = _utc(now)
    if now is None or not isinstance(maximum_age_seconds, int) or maximum_age_seconds <= 0:
        raise StreamHealthError("stream health query is invalid")
    with connection:
        connection.execute("BEGIN")
        verify(connection)
        rows = connection.execute(
            "SELECT event_type,observed_at,event_hash,payload_json "
            "FROM stream_events ORDER BY sequence",
        ).fetchall()
        gaps = open_gaps(connection, now)
        count = connection.execute("SELECT COUNT(*) FROM minute_bars").fetchone()[0]
    market_bars = {}
    trade = None
    subscribed = ()
    for event_type, observed_at, unused_hash, payload in rows:
        at = datetime.datetime.fromisoformat(observed_at)
        if event_type in {"MARKET_SUBSCRIBED", "MARKET_FAILURE", "MARKET_STOPPED"}:
            market_bars.clear()
        if event_type == "MARKET_SUBSCRIBED":
            subscribed = json.loads(payload).get("symbols", ())
        if event_type == "MARKET_BAR":
            bar_item = json.loads(payload)
            ended_at = datetime.datetime.fromtimestamp(
                (bar_item["minute"] + 1) * 60, datetime.timezone.utc,
            )
            market_bars[bar_item["symbol"]] = min(at, ended_at)
        if event_type == "TRADE_LISTENING":
            trade = at
        if event_type in {"TRADE_FAILURE", "TRADE_STOPPED"}:
            trade = None
    required = set(symbols) or set(subscribed) or set(market_bars)
    market = (min(market_bars[symbol] for symbol in required)
              if required and required.issubset(market_bars) else None)
    recent = (market is not None and trade is not None
              and 0 <= (now - market).total_seconds() <= maximum_age_seconds
              and trade <= now)
    last = datetime.datetime.fromisoformat(rows[-1][1]) if rows else None
    status = "HEALTHY" if recent and not gaps else "DEGRADED"
    return Health(status, market, trade, gaps, count, last,
                  rows[-1][2] if rows else GENESIS)
