#!/usr/bin/env python3
"""Append-only readiness evidence registry used by the local operator console."""

import datetime
import hashlib
import json
import os
import sqlite3


GENESIS = "0" * 64
ALLOWED = {
    "CALENDAR": {"VERIFIED"},
    "FX": {"VERIFIED"},
    "UNIVERSE": {"FROZEN"},
    "AVAILABILITY": {"EMPIRICALLY_VERIFIED", "INSUFFICIENT_EVIDENCE"},
    "DATASET": {"CERTIFICATION_ELIGIBLE", "RESEARCH_ONLY"},
    # Current evaluator is development-only. A generic artifact digest cannot
    # attest the preregistered final experiment or its single holdout evaluation.
    "QUANT_GATE": {"REJECT", "INSUFFICIENT_EVIDENCE"},
    "STREAM": {"HEALTHY", "DEGRADED"},
    "PREFLIGHT": {"PASS", "BLOCK"},
}


class ReadinessRegistryError(ValueError):
    pass


def _utc(value):
    if (not isinstance(value, datetime.datetime) or value.tzinfo is None
            or value.utcoffset() is None):
        return None
    return value.astimezone(datetime.timezone.utc)


def _hash(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA busy_timeout=10000")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS readiness_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            status TEXT NOT NULL,
            artifact_hash TEXT NOT NULL,
            artifact_path TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            expires_at TEXT,
            details_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    return connection


def record(connection, kind, status, artifact_hash, artifact_path, observed_at,
           details=None, expires_at=None):
    observed_at, expires_at = _utc(observed_at), _utc(expires_at) if expires_at else None
    if (kind not in ALLOWED or status not in ALLOWED[kind] or observed_at is None
            or not isinstance(artifact_hash, str) or len(artifact_hash) != 64
            or not isinstance(artifact_path, str) or not artifact_path
            or (expires_at is not None and expires_at <= observed_at)):
        raise ReadinessRegistryError("readiness evidence is invalid")
    try:
        int(artifact_hash, 16)
    except ValueError as exc:
        raise ReadinessRegistryError("artifact hash is invalid") from exc
    details_json = json.dumps(
        {} if details is None else details, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    )
    if connection.in_transaction:
        raise ReadinessRegistryError("readiness write requires its own transaction")
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        rows = _verified_rows(connection)
        previous = rows[-1][-1] if rows else GENESIS
        projection = {
            "kind": kind, "status": status, "artifact_hash": artifact_hash,
            "artifact_path": os.path.abspath(artifact_path),
            "observed_at": observed_at.isoformat(),
            "expires_at": expires_at.isoformat() if expires_at else None,
            "details_json": details_json, "previous_hash": previous,
        }
        event_hash = _hash(projection)
        connection.execute(
            "INSERT INTO readiness_events(kind,status,artifact_hash,artifact_path,observed_at,"
            "expires_at,details_json,previous_hash,event_hash) VALUES(?,?,?,?,?,?,?,?,?)",
            (kind, status, artifact_hash, projection["artifact_path"],
             projection["observed_at"], projection["expires_at"], details_json,
             previous, event_hash),
        )
    return event_hash


def _verified_rows(connection):
    rows = connection.execute(
        "SELECT kind,status,artifact_hash,artifact_path,observed_at,expires_at,"
        "details_json,previous_hash,event_hash FROM readiness_events ORDER BY sequence",
    ).fetchall()
    previous = GENESIS
    for kind, status, digest, path, observed, expires, details, stored_previous, event_hash in rows:
        projection = {
            "kind": kind, "status": status, "artifact_hash": digest,
            "artifact_path": path, "observed_at": observed,
            "expires_at": expires, "details_json": details,
            "previous_hash": stored_previous,
        }
        if stored_previous != previous or _hash(projection) != event_hash:
            raise ReadinessRegistryError("readiness registry hash chain is invalid")
        previous = event_hash
    return rows


def verify(connection):
    _verified_rows(connection)
    return True


def _artifact_matches(path, digest):
    if not os.path.isfile(path):
        return False
    hasher = hashlib.sha256()
    try:
        with open(path, "rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                hasher.update(block)
    except OSError:
        return False
    return hasher.hexdigest() == digest


def latest(connection, now):
    now = _utc(now)
    if now is None:
        raise ReadinessRegistryError("readiness time is invalid")
    # Do not re-query the table between verification and use.
    rows = _verified_rows(connection)
    result = {}
    for kind, status, digest, path, observed, expires, details, _, _ in rows:
        # Keep unsupported historical events visible for audit, never actionable.
        valid = (status in ALLOWED.get(kind, ())
                 and datetime.datetime.fromisoformat(observed) <= now
                 and _artifact_matches(path, digest)
                 and (expires is None or datetime.datetime.fromisoformat(expires) > now))
        result[kind] = {
            "status": status, "artifact_hash": digest, "artifact_path": path,
            "observed_at": observed, "expires_at": expires,
            "details": json.loads(details), "valid": valid,
        }
    return result


def external_flags(connection, credentials_ready, owner_authorized, now):
    items = latest(connection, now)
    ready = lambda kind, status: (
        kind in items and items[kind]["valid"] and items[kind]["status"] == status
    )
    return {
        "credentials_ready": bool(credentials_ready),
        "fx_ready": ready("FX", "VERIFIED"),
        "dataset_ready": ready("DATASET", "CERTIFICATION_ELIGIBLE"),
        "stream_ready": ready("STREAM", "HEALTHY"),
        "strategy_certified": ready("QUANT_GATE", "PASS"),
        "preflight_ready": ready("PREFLIGHT", "PASS"),
        "owner_authorized": bool(owner_authorized),
    }
