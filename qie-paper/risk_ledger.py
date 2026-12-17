#!/usr/bin/env python3
"""Append-only realized PnL ledger and one-way paper kill switch."""

import importlib.util
import datetime
import hashlib
import hmac
import os
import tempfile
from pathlib import Path
import json
import sqlite3
import time
from typing import NamedTuple


_policy_spec = importlib.util.spec_from_file_location(
    "qie_capital_policy", Path(__file__).resolve().parents[1] / "qie-research" / "policy.py")
policy = importlib.util.module_from_spec(_policy_spec)
_policy_spec.loader.exec_module(policy)


CAPITAL_MINOR = policy.CAPITAL_MINOR
POLICY_SCHEMA = "qie.paper-risk.v4"
DAILY_STOP_MINOR = 300
WEEKLY_STOP_MINOR = 600
DRAWDOWN_PAUSE_MINOR = 1_000
HARD_STOP_MINOR = 2_000
GENESIS = "0" * 64


class RiskLedgerError(ValueError):
    pass


class RiskState(NamedTuple):
    capital_minor: int
    equity_minor: int
    realized_total_minor: int
    daily_loss_minor: int
    weekly_loss_minor: int
    drawdown_minor: int
    kill_switch: bool
    execution_allowed: bool
    reasons: tuple
    event_count: int
    head_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _new_york_date(value):
    """Use the post-2007 US DST rule without an unapproved tzdata dependency."""
    moment = _utc(value)
    if moment is None or moment.year < 2007:
        raise RiskLedgerError("New York risk day is unavailable")
    march = datetime.date(moment.year, 3, 1)
    november = datetime.date(moment.year, 11, 1)
    spring = march + datetime.timedelta(days=(6 - march.weekday()) % 7 + 7)
    autumn = november + datetime.timedelta(days=(6 - november.weekday()) % 7)
    starts = datetime.datetime.combine(spring, datetime.time(7), datetime.timezone.utc)
    ends = datetime.datetime.combine(autumn, datetime.time(6), datetime.timezone.utc)
    offset = -4 if starts <= moment < ends else -5
    return (moment + datetime.timedelta(hours=offset)).date()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class RiskConnection(sqlite3.Connection):
    anchor = None


class RiskAnchor:
    def __init__(self, path, key):
        if not isinstance(key, bytes) or len(key) != 32:
            raise RiskLedgerError("invalid risk anchor key")
        self.path = Path(path)
        self._key = hmac.digest(key, b"QIE/risk-head/v1", "sha256")

    def _record(self, identity, head, count):
        body = _canonical([POLICY_SCHEMA, CAPITAL_MINOR, identity, head, count]).encode()
        return body + b"\n" + hmac.digest(self._key, body, "sha256").hex().encode()

    def check(self, identity, head, count):
        try:
            actual = self.path.read_bytes()
        except OSError as exc:
            raise RiskLedgerError("missing risk anchor; reconcile before restart") from exc
        if not hmac.compare_digest(actual, self._record(identity, head, count)):
            raise RiskLedgerError("risk head mismatch; reconcile before restart")

    def publish(self, identity, head, count):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(self._record(identity, head, count))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)


def _identity(connection):
    if not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name='risk_anchor_identity'").fetchone():
        return None
    row = connection.execute("SELECT identity FROM risk_anchor_identity WHERE id=1").fetchone()
    if not row:
        raise RiskLedgerError("risk anchor identity missing")
    return row[0]


def is_enrolled(connection):
    return _identity(connection) is not None


def bind_anchor(connection, anchor, *, initialize=False):
    """Only an empty, never-bound ledger can enroll. No automatic re-signing."""
    if initialize:
        connection.execute("BEGIN IMMEDIATE")
    try:
        if _identity(connection) is None:
            if (not initialize or anchor.path.exists()
                    or connection.execute("SELECT 1 FROM paper_risk_events LIMIT 1").fetchone()):
                raise RiskLedgerError("unanchored risk history requires reconciliation")
            identity = os.urandom(32).hex()
            connection.execute("CREATE TABLE risk_anchor_identity (id INTEGER PRIMARY KEY CHECK(id=1), "
                               "identity TEXT NOT NULL)")
            connection.execute("INSERT INTO risk_anchor_identity VALUES(1,?)", (identity,))
            anchor.publish(identity, GENESIS, 0)
        connection.anchor = anchor
        verify(connection)
        if initialize:
            connection.execute("COMMIT")
    except Exception:
        if initialize and connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None, factory=RiskConnection)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_risk_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_paper_settlement
        ON paper_risk_events(entity_id) WHERE event_type = 'SETTLEMENT'
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_risk_policy (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            schema_version TEXT NOT NULL,
            capital_minor INTEGER NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_kill_latch (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            activated_at TEXT NOT NULL,
            reason TEXT NOT NULL,
            monotonic_ns INTEGER NOT NULL
        )
    """)
    connection.execute("""CREATE TRIGGER IF NOT EXISTS paper_kill_latch_no_delete
        BEFORE DELETE ON paper_kill_latch BEGIN SELECT RAISE(ABORT, 'kill latch is permanent'); END""")
    connection.execute("""CREATE TRIGGER IF NOT EXISTS paper_kill_latch_no_update
        BEFORE UPDATE ON paper_kill_latch BEGIN SELECT RAISE(ABORT, 'kill latch is permanent'); END""")
    connection.execute("BEGIN IMMEDIATE")
    try:
        marker = connection.execute(
            "SELECT schema_version,capital_minor FROM paper_risk_policy WHERE id=1"
        ).fetchone()
        if marker is None:
            if connection.execute("SELECT COUNT(*) FROM paper_risk_events").fetchone()[0]:
                raise RiskLedgerError("legacy paper risk events require explicit migration")
            connection.execute(
                "INSERT INTO paper_risk_policy VALUES(1,?,?)",
                (POLICY_SCHEMA, CAPITAL_MINOR),
            )
        elif marker != (POLICY_SCHEMA, CAPITAL_MINOR):
            if (marker in {("qie.paper-risk.v2", 100_000), ("qie.paper-risk.v3", 20_000)}
                    and not is_enrolled(connection)
                    and not connection.execute("SELECT 1 FROM paper_kill_latch").fetchone()
                    and connection.execute("SELECT COUNT(*) FROM paper_risk_events").fetchone()[0] == 0):
                connection.execute("UPDATE paper_risk_policy SET schema_version=?, capital_minor=? WHERE id=1",
                                   (POLICY_SCHEMA, CAPITAL_MINOR))
            else:
                raise RiskLedgerError("paper risk policy version mismatch")
        prior_kill = connection.execute(
            "SELECT occurred_at,payload_json FROM paper_risk_events "
            "WHERE event_type='KILL_SWITCH_ON' ORDER BY sequence LIMIT 1"
        ).fetchone()
        if prior_kill is not None:
            connection.execute(
                "INSERT OR IGNORE INTO paper_kill_latch VALUES(1,?,?,?)",
                (prior_kill[0], json.loads(prior_kill[1])["reason"], time.monotonic_ns()),
            )
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        connection.close()
        raise
    return connection


def _verify_policy(connection):
    try:
        marker = connection.execute(
            "SELECT schema_version,capital_minor FROM paper_risk_policy WHERE id=1"
        ).fetchone()
    except sqlite3.DatabaseError as exc:
        raise RiskLedgerError("paper risk policy marker unavailable") from exc
    if marker != (POLICY_SCHEMA, CAPITAL_MINOR):
        raise RiskLedgerError("paper risk policy version mismatch")


def verify(connection):
    previous = GENESIS
    rows = connection.execute(
        "SELECT event_type,entity_id,occurred_at,payload_json,previous_hash,event_hash "
        "FROM paper_risk_events ORDER BY sequence"
    ).fetchall()
    for event_type, entity_id, occurred_at, payload_json, previous_hash, event_hash in rows:
        projection = {"event_type": event_type, "entity_id": entity_id,
                      "occurred_at": occurred_at, "payload_json": payload_json,
                      "previous_hash": previous_hash}
        if previous_hash != previous or event_hash != _hash(projection):
            raise RiskLedgerError("paper risk ledger integrity failure")
        previous = event_hash
    identity = _identity(connection)
    anchor = getattr(connection, "anchor", None)
    if identity is not None or anchor is not None:
        if identity is None or anchor is None:
            raise RiskLedgerError("risk anchor required")
        anchor.check(identity, previous, len(rows))
    return previous, len(rows)


def _append(connection, event_type, entity_id, occurred_at, payload):
    occurred_at = _utc(occurred_at)
    if occurred_at is None or not str(entity_id).strip():
        raise RiskLedgerError("paper risk event identity is invalid")
    payload_json = _canonical(payload)
    connection.execute("BEGIN IMMEDIATE")
    try:
        previous, count = verify(connection)
        if event_type == "SETTLEMENT_PENDING" and connection.execute(
                "SELECT 1 FROM paper_risk_events WHERE event_type='SETTLEMENT' "
                "AND json_extract(payload_json,'$.recommendation_hash')=?", (entity_id,)).fetchone():
            raise RiskLedgerError("concurrent settlement requires reconciliation")
        if event_type in {"SETTLEMENT_PENDING", "SETTLEMENT"} and "execution_id" in payload:
            prior = connection.execute(
                "SELECT payload_json,event_hash,occurred_at FROM paper_risk_events "
                "WHERE event_type=? AND entity_id=?", (event_type, entity_id)).fetchone()
            if prior:
                if prior[0] != payload_json or (event_type == "SETTLEMENT" and prior[2] != occurred_at.isoformat()):
                    raise RiskLedgerError("conflicting execution evidence")
                connection.execute("COMMIT")
                return prior[1]
            if event_type == "SETTLEMENT" and connection.execute(
                    "SELECT 1 FROM paper_risk_events WHERE event_type='SETTLEMENT' "
                    "AND json_extract(payload_json,'$.recommendation_hash')=?",
                    (payload["recommendation_hash"],)).fetchone():
                raise RiskLedgerError("recommendation already settled")
            if event_type == "SETTLEMENT":
                fills = payload["details"].get("fills", [{"execution_id": entity_id}])
                ids = [fill["execution_id"] for fill in fills]
                if (not ids or ids[-1] != entity_id or len(ids) != len(set(ids))
                        or any(not isinstance(i, str) or not i.strip() for i in ids)):
                    raise RiskLedgerError("invalid settlement execution identities")
                for execution in ids:
                    if connection.execute(
                            "SELECT 1 FROM paper_risk_events AS e WHERE e.event_type='SETTLEMENT' "
                            "AND (e.entity_id=? OR EXISTS (SELECT 1 FROM "
                            "json_each(e.payload_json, '$.details.fills') AS f "
                            "WHERE json_extract(f.value,'$.execution_id')=?)) LIMIT 1",
                            (execution, execution)).fetchone():
                        raise RiskLedgerError("execution already settled")
        if event_type == "KILL_SWITCH_ON":
            connection.execute(
                "INSERT OR IGNORE INTO paper_kill_latch VALUES(1,?,?,?)",
                (occurred_at.isoformat(), payload["reason"], time.monotonic_ns()),
            )
        projection = {"event_type": event_type, "entity_id": str(entity_id),
                      "occurred_at": occurred_at.isoformat(),
                      "payload_json": payload_json, "previous_hash": previous}
        event_hash = _hash(projection)
        connection.execute(
            "INSERT INTO paper_risk_events(event_type,entity_id,occurred_at,payload_json,previous_hash,event_hash) "
            "VALUES(?,?,?,?,?,?)",
            (event_type, str(entity_id), occurred_at.isoformat(), payload_json,
             previous, event_hash),
        )
        # Publish while holding the SQLite writer lock. An interrupted commit
        # leaves a detectable mismatch, never a silently accepted old head.
        if connection.anchor is not None:
            connection.anchor.publish(_identity(connection), event_hash, count + 1)
        connection.execute("COMMIT")
        return event_hash
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise RiskLedgerError("duplicate paper risk event") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise


def record_settlement(connection, recommendation_hash, session_date,
                      realized_pnl_minor, occurred_at, *, execution_id=None, details=None):
    if (not isinstance(realized_pnl_minor, int) or isinstance(realized_pnl_minor, bool)
            or not isinstance(session_date, str)):
        raise RiskLedgerError("paper settlement is invalid")
    try:
        datetime.date.fromisoformat(session_date)
    except ValueError as exc:
        raise RiskLedgerError("paper settlement date is invalid") from exc
    if session_date != _new_york_date(occurred_at).isoformat():
        raise RiskLedgerError("paper settlement date does not match New York risk day")
    extra = {}
    if execution_id is not None:
        if not isinstance(execution_id, str) or not execution_id.strip() or not details:
            raise RiskLedgerError("execution evidence missing")
        extra = {"execution_id": execution_id, "recommendation_hash": recommendation_hash,
                 "details": details}
    return _append(connection, "SETTLEMENT", execution_id or recommendation_hash, occurred_at, {
        **extra,
        "session_date": session_date, "realized_pnl_minor": realized_pnl_minor,
    })


def activate_kill_switch(connection, reason, occurred_at):
    reason = str(reason).strip()
    if not reason:
        raise RiskLedgerError("kill switch reason is required")
    return _append(connection, "KILL_SWITCH_ON", "paper-kill-switch", occurred_at,
                   {"reason": reason})


def emergency_latch(connection, reason, occurred_at):
    # Independent of the anchor and OMS, including during integrity incidents.
    if not str(reason).strip() or _utc(occurred_at) is None:
        raise RiskLedgerError("invalid emergency latch")
    connection.execute("INSERT OR IGNORE INTO paper_kill_latch VALUES(1,?,?,?)",
                       (_utc(occurred_at).isoformat(), str(reason).strip(), time.monotonic_ns()))


def state(connection, as_of):
    if connection.in_transaction:
        return _state(connection, as_of)
    connection.execute("BEGIN")
    try:
        return _state(connection, as_of)
    finally:
        connection.execute("ROLLBACK")


def _state(connection, as_of):
    as_of = _utc(as_of)
    if as_of is None:
        raise RiskLedgerError("risk state timestamp is invalid")
    _verify_policy(connection)
    head, count = verify(connection)
    settlements = []
    pending = set()
    # The latch survives deletion of a terminal event and never depends on
    # a caller-supplied wall clock that could be moved backwards.
    kill_switch = connection.execute(
        "SELECT 1 FROM paper_kill_latch WHERE id=1"
    ).fetchone() is not None
    for event_type, occurred_at, payload_json in connection.execute(
            "SELECT event_type,occurred_at,payload_json FROM paper_risk_events ORDER BY sequence"):
        event_at = datetime.datetime.fromisoformat(occurred_at)
        if event_at > as_of:
            continue
        payload = json.loads(payload_json)
        if event_type == "SETTLEMENT_PENDING":
            pending.add(payload["recommendation_hash"])
        if event_type == "SETTLEMENT":
            pending.discard(payload.get("recommendation_hash"))
            settlements.append((datetime.date.fromisoformat(payload["session_date"]),
                                payload["realized_pnl_minor"]))
        elif event_type == "KILL_SWITCH_ON":
            kill_switch = True
    today = _new_york_date(as_of)
    monday = today - datetime.timedelta(days=today.weekday())
    total = sum(value for unused_date, value in settlements)
    daily = sum(value for date, value in settlements if date == today)
    weekly = sum(value for date, value in settlements if monday <= date <= today)
    running = CAPITAL_MINOR
    high_water = CAPITAL_MINOR
    for unused_date, value in settlements:
        running += value
        high_water = max(high_water, running)
    equity = CAPITAL_MINOR + total
    drawdown = max(0, high_water - equity)
    daily_loss, weekly_loss = max(0, -daily), max(0, -weekly)
    reasons = []
    if pending:
        reasons.append("SETTLEMENT_PENDING")
    if kill_switch:
        reasons.append("KILL_SWITCH_ACTIVE")
    if daily_loss >= DAILY_STOP_MINOR:
        reasons.append("DAILY_LOSS_STOP")
    if weekly_loss >= WEEKLY_STOP_MINOR:
        reasons.append("WEEKLY_LOSS_STOP")
    if drawdown >= HARD_STOP_MINOR:
        reasons.append("HARD_DRAWDOWN_STOP")
    elif drawdown >= DRAWDOWN_PAUSE_MINOR:
        reasons.append("DRAWDOWN_PAUSE")
    return RiskState(
        CAPITAL_MINOR, equity, total, daily_loss, weekly_loss, drawdown,
        kill_switch, not reasons, tuple(reasons) if reasons else ("OK",), count, head,
    )
