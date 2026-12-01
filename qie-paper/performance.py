#!/usr/bin/env python3
"""Append-only paper recommendation and outcome registry for QIE."""

import datetime
import hashlib
import json
import sqlite3
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class PerformanceError(ValueError):
    pass


class PaperProgress(NamedTuple):
    sessions_observed: int
    recommendations: int
    no_trade: int
    completed_trades: int
    mean_realized_net_r: object
    mean_backtest_expected_r: object
    mean_expectation_error_r: object
    certification_sessions_remaining: int
    head_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise PerformanceError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise PerformanceError("%s is not finite" % name)
    return result


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_performance_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            recommendation_hash TEXT NOT NULL,
            event_type TEXT NOT NULL,
            session_date TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_paper_recommendation
        ON paper_performance_events(recommendation_hash)
        WHERE event_type = 'RECOMMENDATION'
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_paper_outcome
        ON paper_performance_events(recommendation_hash)
        WHERE event_type = 'OUTCOME'
    """)
    return connection


def _head(connection):
    row = connection.execute(
        "SELECT event_hash FROM paper_performance_events ORDER BY sequence DESC LIMIT 1"
    ).fetchone()
    return "0" * 64 if row is None else row[0]


def _append(connection, recommendation_hash, event_type, session_date,
            occurred_at, payload):
    occurred_at = _utc(occurred_at)
    if occurred_at is None or not _is_hash(recommendation_hash):
        raise PerformanceError("performance event provenance is invalid")
    try:
        datetime.date.fromisoformat(session_date)
    except (TypeError, ValueError) as exc:
        raise PerformanceError("performance session date is invalid") from exc
    payload_json = _canonical(payload)
    connection.execute("BEGIN IMMEDIATE")
    try:
        previous = _head(connection)
        projection = {
            "recommendation_hash": recommendation_hash,
            "event_type": event_type, "session_date": session_date,
            "occurred_at": occurred_at.isoformat(), "payload_json": payload_json,
            "previous_hash": previous,
        }
        event_hash = _hash(projection)
        connection.execute(
            """INSERT INTO paper_performance_events(
                   recommendation_hash, event_type, session_date, occurred_at,
                   payload_json, previous_hash, event_hash
               ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (recommendation_hash, event_type, session_date,
             occurred_at.isoformat(), payload_json, previous, event_hash),
        )
        connection.execute("COMMIT")
        return event_hash
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise PerformanceError("duplicate performance event") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise


def record_recommendation(connection, recommendation_hash, session_date,
                          status, strategy_id, expected_net_r, occurred_at):
    if status not in {"NO_TRADE", "READY_FOR_OWNER_PAPER_APPROVAL"}:
        raise PerformanceError("recommendation status is invalid")
    expected = _decimal(expected_net_r, "expected net R")
    return _append(connection, recommendation_hash, "RECOMMENDATION", session_date,
                   occurred_at, {"status": status, "strategy_id": str(strategy_id),
                                 "expected_net_r": format(expected, "f")})


def record_outcome(connection, recommendation_hash, session_date,
                   realized_net_r, exit_reason, occurred_at):
    row = connection.execute(
        """SELECT session_date, payload_json FROM paper_performance_events
           WHERE recommendation_hash = ? AND event_type = 'RECOMMENDATION'""",
        (recommendation_hash,),
    ).fetchone()
    if row is None:
        raise PerformanceError("outcome has no registered recommendation")
    if row[0] != session_date:
        raise PerformanceError("outcome session differs from recommendation session")
    recommendation = json.loads(row[1])
    if recommendation["status"] == "NO_TRADE":
        raise PerformanceError("NO_TRADE cannot have an executed outcome")
    realized = _decimal(realized_net_r, "realized net R")
    return _append(connection, recommendation_hash, "OUTCOME", session_date,
                   occurred_at, {"realized_net_r": format(realized, "f"),
                                 "exit_reason": str(exit_reason)})


def verify(connection):
    previous = "0" * 64
    rows = connection.execute(
        """SELECT recommendation_hash, event_type, session_date, occurred_at,
                  payload_json, previous_hash, event_hash
           FROM paper_performance_events ORDER BY sequence"""
    ).fetchall()
    for rec_hash, event_type, session_date, occurred_at, payload_json, previous_hash, event_hash in rows:
        projection = {
            "recommendation_hash": rec_hash, "event_type": event_type,
            "session_date": session_date, "occurred_at": occurred_at,
            "payload_json": payload_json, "previous_hash": previous_hash,
        }
        if previous_hash != previous or event_hash != _hash(projection):
            raise PerformanceError("performance event chain integrity failure")
        previous = event_hash
    return previous


def progress(connection, certification_sessions=60):
    if (not isinstance(certification_sessions, int)
            or isinstance(certification_sessions, bool) or certification_sessions < 1):
        raise PerformanceError("certification session target is invalid")
    head = verify(connection)
    rows = connection.execute(
        "SELECT event_type, session_date, payload_json FROM paper_performance_events ORDER BY sequence"
    ).fetchall()
    sessions = {row[1] for row in rows}
    recommendations = [json.loads(row[2]) for row in rows if row[0] == "RECOMMENDATION"]
    outcomes = {}
    for rec_hash, payload in connection.execute(
            """SELECT recommendation_hash, payload_json FROM paper_performance_events
               WHERE event_type = 'OUTCOME'"""):
        outcomes[rec_hash] = json.loads(payload)
    pairs = []
    for rec_hash, payload in connection.execute(
            """SELECT recommendation_hash, payload_json FROM paper_performance_events
               WHERE event_type = 'RECOMMENDATION'"""):
        if rec_hash in outcomes:
            pairs.append((_decimal(payload and json.loads(payload)["expected_net_r"], "expected"),
                          _decimal(outcomes[rec_hash]["realized_net_r"], "realized")))
    mean_expected = None if not pairs else sum(pair[0] for pair in pairs) / Decimal(len(pairs))
    mean_realized = None if not pairs else sum(pair[1] for pair in pairs) / Decimal(len(pairs))
    error = None if not pairs else mean_realized - mean_expected
    return PaperProgress(
        len(sessions), len(recommendations),
        sum(item["status"] == "NO_TRADE" for item in recommendations),
        len(pairs), None if mean_realized is None else format(mean_realized, "f"),
        None if mean_expected is None else format(mean_expected, "f"),
        None if error is None else format(error, "f"),
        max(0, certification_sessions - len(sessions)), head,
    )
