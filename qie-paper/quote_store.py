#!/usr/bin/env python3
"""Append-only, hash-chained IEX quote observations for later cost research."""

import hashlib
import datetime
import json
import os
import sqlite3
from decimal import Decimal, InvalidOperation


GENESIS = "0" * 64
SCHEMA = "qie.quote-observation.v1"
SYMBOLS = ("SPY", "AAPL", "MSFT", "NVDA", "QQQ")
FRESH_SECONDS = 30
REVIEW_MIN_QUOTES = 100
REVIEW_MIN_SESSIONS = 5


class QuoteStoreError(ValueError):
    pass


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def connect(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS quote_observations(
          sequence INTEGER PRIMARY KEY AUTOINCREMENT,
          captured_at TEXT NOT NULL,
          document_json TEXT NOT NULL,
          previous_hash TEXT NOT NULL,
          event_hash TEXT NOT NULL UNIQUE
        )
    """)
    return connection


def verify(connection):
    previous = GENESIS
    count = 0
    for sequence, captured_at, document_json, stored_previous, event_hash in connection.execute(
            "SELECT sequence,captured_at,document_json,previous_hash,event_hash "
            "FROM quote_observations ORDER BY sequence"):
        if sequence != count + 1 or stored_previous != previous:
            raise QuoteStoreError("quote chain sequence or link is invalid")
        try:
            document = json.loads(document_json)
        except json.JSONDecodeError as exc:
            raise QuoteStoreError("quote chain document is invalid") from exc
        if (document.get("schema_version") != SCHEMA
                or document.get("captured_at") != captured_at
                or document.get("content_hash") != _hash({
                    key: value for key, value in document.items()
                    if key != "content_hash"})):
            raise QuoteStoreError("quote chain content integrity failed")
        expected = _hash({"captured_at": captured_at,
                          "document_json": document_json,
                          "previous_hash": previous})
        if expected != event_hash:
            raise QuoteStoreError("quote chain event integrity failed")
        previous = event_hash
        count += 1
    return previous, count


def append(connection, document):
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA
            or document.get("content_hash") != _hash({
                key: value for key, value in document.items()
                if key != "content_hash"})):
        raise QuoteStoreError("quote document integrity failed")
    captured_at = document.get("captured_at")
    if not isinstance(captured_at, str):
        raise QuoteStoreError("quote capture timestamp is invalid")
    document_json = _canonical(document)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT captured_at,event_hash FROM quote_observations "
            "ORDER BY sequence DESC LIMIT 1").fetchone()
        if row and captured_at <= row[0]:
            raise QuoteStoreError("quote capture timestamp is not increasing")
        previous = row[1] if row else GENESIS
        event_hash = _hash({"captured_at": captured_at,
                            "document_json": document_json,
                            "previous_hash": previous})
        connection.execute(
            "INSERT INTO quote_observations(captured_at,document_json,previous_hash,event_hash) "
            "VALUES(?,?,?,?)",
            (captured_at, document_json, previous, event_hash))
    return event_hash


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None:
        raise QuoteStoreError("quote analysis timestamp is invalid")
    return value.astimezone(datetime.timezone.utc)


def _percentile(values, numerator, denominator):
    ordered = sorted(values)
    index = max(0, (len(ordered) * numerator + denominator - 1) // denominator - 1)
    return format(ordered[index], "f")


def analyze(connection, sessions, now):
    """Produce a diagnostic report; it never certifies costs or trading readiness."""
    now = _utc(now)
    checked = []
    for start, end in sessions:
        start, end = _utc(start), _utc(end)
        if start >= end or end > now + datetime.timedelta(days=45):
            raise QuoteStoreError("quote analysis session is invalid")
        checked.append((start, end))
    checked.sort()
    if any(checked[index][0] < checked[index - 1][1]
           for index in range(1, len(checked))):
        raise QuoteStoreError("quote analysis sessions overlap")
    by_symbol = {symbol: {"valid": [], "sessions": set(),
                          "seen": set(), "duplicates": 0,
                          "invalid_in_session": 0, "stale_in_session": 0,
                          "missing_in_session": 0, "outside_session": 0}
                 for symbol in SYMBOLS}
    connection.execute("BEGIN")
    try:
        head, event_count = verify(connection)
        for captured_at, document_json in connection.execute(
                "SELECT captured_at,document_json FROM quote_observations ORDER BY sequence"):
            captured = _utc(datetime.datetime.fromisoformat(captured_at))
            if captured > now + datetime.timedelta(seconds=5):
                raise QuoteStoreError("quote capture is in the future")
            document = json.loads(document_json)
            items = document["items"]
            if (not isinstance(items, list) or len(items) != len(SYMBOLS)
                    or [item.get("symbol") for item in items] != list(SYMBOLS)):
                raise QuoteStoreError("quote analysis item shape is invalid")
            session = next(((start, end) for start, end in checked
                            if start <= captured < end), None)
            for item in items:
                row = by_symbol[item["symbol"]]
                if session is None:
                    row["outside_session"] += 1
                elif item["status"] == "INVALID_QUOTE":
                    row["invalid_in_session"] += 1
                elif item["status"] == "NO_QUOTE":
                    row["missing_in_session"] += 1
                elif item["status"] == "OBSERVED":
                    quoted = _utc(datetime.datetime.fromisoformat(item["timestamp"]))
                    age = (captured - quoted).total_seconds()
                    if not (session[0] <= quoted <= captured and 0 <= age <= FRESH_SECONDS):
                        row["stale_in_session"] += 1
                        continue
                    if item["timestamp"] in row["seen"]:
                        row["duplicates"] += 1
                        continue
                    try:
                        spread = Decimal(str(item["spread_bps"]))
                    except (InvalidOperation, TypeError) as exc:
                        raise QuoteStoreError("quote spread is invalid") from exc
                    if not spread.is_finite() or spread < 0:
                        raise QuoteStoreError("quote spread is invalid")
                    row["seen"].add(item["timestamp"])
                    row["valid"].append(spread)
                    row["sessions"].add(session[0].date().isoformat())
                else:
                    raise QuoteStoreError("quote status is invalid")
    finally:
        connection.rollback()
    rows = []
    for symbol in SYMBOLS:
        data = by_symbol[symbol]
        samples = data["valid"]
        session_count = len(data["sessions"])
        rows.append({"symbol": symbol, "valid_distinct_quotes": len(samples),
                     "regular_sessions": session_count,
                     "invalid_in_session": data["invalid_in_session"],
                     "stale_in_session": data["stale_in_session"],
                     "missing_in_session": data["missing_in_session"],
                     "duplicate_timestamps": data["duplicates"],
                     "outside_session_captures": data["outside_session"],
                     "spread_bps_p50": _percentile(samples, 1, 2) if samples else None,
                     "spread_bps_p95": _percentile(samples, 95, 100) if samples else None,
                     "spread_bps_max": format(max(samples), "f") if samples else None,
                     "review_sample_ready": len(samples) >= REVIEW_MIN_QUOTES
                     and session_count >= REVIEW_MIN_SESSIONS})
    return {"scope": "DIAGNOSTIC_ONLY_IEX_NOT_NBBO",
            "status": "READY_FOR_COST_REVIEW" if all(
                row["review_sample_ready"] for row in rows) else "INSUFFICIENT_SAMPLE",
            "review_min_quotes_per_symbol": REVIEW_MIN_QUOTES,
            "review_min_sessions_per_symbol": REVIEW_MIN_SESSIONS,
            "calendar_session_count": len(checked), "observed_at": now.isoformat(),
            "ledger_head": head, "ledger_events": event_count,
            "by_symbol": rows}
