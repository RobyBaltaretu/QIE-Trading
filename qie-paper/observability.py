#!/usr/bin/env python3
"""Secret-safe append-only audit events and readiness metrics for QIE paper."""

import datetime
import hashlib
import json
import sqlite3
from typing import NamedTuple


AUDIT_SCHEMA = "qie.paper-audit.v1"
GENESIS_HASH = "0" * 64
FORBIDDEN_KEYS = ("secret", "password", "authorization", "api_key", "token", "credential")


class AuditError(ValueError):
    pass


class AuditEvent(NamedTuple):
    run_id: str
    component: str
    severity: str
    code: str
    occurred_at: datetime.datetime
    payload: dict


class AuditHealth(NamedTuple):
    total_events: int
    error_events: int
    warning_events: int
    no_trade_events: int
    unknown_submission_events: int
    latest_event_at: object
    head_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _validate_payload(value, path="payload"):
    if isinstance(value, dict):
        for key, child in value.items():
            lower = str(key).lower()
            if any(forbidden in lower for forbidden in FORBIDDEN_KEYS):
                raise AuditError("secret-like field forbidden at %s.%s" % (path, key))
            _validate_payload(child, "%s.%s" % (path, key))
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _validate_payload(child, "%s[%d]" % (path, index))
    elif value is not None and not isinstance(value, (str, int, float, bool)):
        raise AuditError("audit payload contains unsupported value")


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_audit_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            component TEXT NOT NULL,
            severity TEXT NOT NULL,
            code TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    return connection


def _head(connection):
    row = connection.execute(
        "SELECT event_hash FROM paper_audit_events ORDER BY sequence DESC LIMIT 1"
    ).fetchone()
    return GENESIS_HASH if row is None else row[0]


def record(connection, event):
    if not isinstance(event, AuditEvent):
        raise AuditError("audit event is invalid")
    occurred = _utc(event.occurred_at)
    if (occurred is None or not str(event.run_id).strip()
            or not str(event.component).strip() or not str(event.code).strip()
            or event.severity not in {"INFO", "WARNING", "ERROR"}
            or not isinstance(event.payload, dict)):
        raise AuditError("audit event identity is invalid")
    _validate_payload(event.payload)
    payload_json = _canonical(event.payload)
    connection.execute("BEGIN IMMEDIATE")
    try:
        previous = _head(connection)
        projection = {
            "run_id": event.run_id, "component": event.component,
            "severity": event.severity, "code": event.code,
            "occurred_at": occurred.isoformat(), "payload_json": payload_json,
            "previous_hash": previous,
        }
        event_hash = _hash(projection)
        connection.execute(
            """INSERT INTO paper_audit_events(
                   run_id, component, severity, code, occurred_at,
                   payload_json, previous_hash, event_hash
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (event.run_id, event.component, event.severity, event.code,
             occurred.isoformat(), payload_json, previous, event_hash),
        )
        connection.execute("COMMIT")
        return event_hash
    except Exception:
        connection.execute("ROLLBACK")
        raise


def verify(connection):
    previous = GENESIS_HASH
    rows = connection.execute(
        """SELECT run_id, component, severity, code, occurred_at,
                  payload_json, previous_hash, event_hash
           FROM paper_audit_events ORDER BY sequence"""
    ).fetchall()
    for run_id, component, severity, code, occurred_at, payload_json, previous_hash, event_hash in rows:
        projection = {
            "run_id": run_id, "component": component, "severity": severity,
            "code": code, "occurred_at": occurred_at,
            "payload_json": payload_json, "previous_hash": previous_hash,
        }
        if previous_hash != previous or event_hash != _hash(projection):
            raise AuditError("paper audit chain integrity failure")
        previous = event_hash
    return previous, len(rows)


def health(connection):
    head, count = verify(connection)
    counts = dict(connection.execute(
        "SELECT severity, COUNT(*) FROM paper_audit_events GROUP BY severity"
    ).fetchall())
    code_counts = dict(connection.execute(
        "SELECT code, COUNT(*) FROM paper_audit_events GROUP BY code"
    ).fetchall())
    latest = connection.execute(
        "SELECT occurred_at FROM paper_audit_events ORDER BY sequence DESC LIMIT 1"
    ).fetchone()
    return AuditHealth(
        count, counts.get("ERROR", 0), counts.get("WARNING", 0),
        code_counts.get("NO_TRADE", 0),
        code_counts.get("SUBMISSION_UNKNOWN", 0),
        None if latest is None else latest[0], head,
    )
