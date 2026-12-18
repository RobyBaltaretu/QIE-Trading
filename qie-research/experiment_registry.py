#!/usr/bin/env python3
"""Append-only experiment registry for QIE research and holdout governance."""

import datetime
import hashlib
import json
import sqlite3
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


REGISTRY_SCHEMA = "qie.experiment-registry.v1"
GENESIS_HASH = "0" * 64


class RegistryError(ValueError):
    pass


class EventType(str, Enum):
    REGISTERED = "REGISTERED"
    FOLD_RECORDED = "FOLD_RECORDED"
    HOLDOUT_EVALUATED = "HOLDOUT_EVALUATED"
    FINALIZED = "FINALIZED"


class FinalOutcome(str, Enum):
    QUANT_GATE_PASS = "QUANT_GATE_PASS"
    REJECT = "REJECT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ExperimentSpec(NamedTuple):
    schema_version: str
    experiment_id: str
    strategy_id: str
    strategy_version: str
    hypothesis_index: int
    adjusted_alpha: str
    protocol_hash: str
    data_hash: str
    code_hash: str
    config_hash: str
    holdout_start: object = None
    holdout_end: object = None
    variant_hashes: str = ""


class ExperimentState(NamedTuple):
    spec: ExperimentSpec
    folds: tuple
    holdout_metrics_hash: object
    final_outcome: object
    final_metrics_hash: object
    event_count: int
    head_hash: str


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _timestamp(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise RegistryError("event timestamp must be timezone-aware")
    return value.astimezone(datetime.timezone.utc).isoformat()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _event_hash(experiment_id, event_type, payload_json, recorded_at, previous_hash):
    return hashlib.sha256(_canonical({
        "experiment_id": experiment_id,
        "event_type": event_type,
        "payload_json": payload_json,
        "recorded_at": recorded_at,
        "previous_hash": previous_hash,
    }).encode("utf-8")).hexdigest()


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS development_results (
            experiment_id TEXT PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS experiment_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            experiment_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS experiment_events_by_experiment
        ON experiment_events(experiment_id, sequence)
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_registration_per_experiment
        ON experiment_events(experiment_id) WHERE event_type = 'REGISTERED'
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_hypothesis_per_strategy
        ON experiment_events(
            json_extract(payload_json, '$.strategy_id'),
            json_extract(payload_json, '$.hypothesis_index')
        ) WHERE event_type = 'REGISTERED'
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_holdout_per_experiment
        ON experiment_events(experiment_id) WHERE event_type = 'HOLDOUT_EVALUATED'
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_finalization_per_experiment
        ON experiment_events(experiment_id) WHERE event_type = 'FINALIZED'
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_fold_id_per_experiment
        ON experiment_events(experiment_id, json_extract(payload_json, '$.fold_id'))
        WHERE event_type = 'FOLD_RECORDED'
    """)
    return connection


def _validate_spec(spec):
    if not isinstance(spec, ExperimentSpec) or spec.schema_version != REGISTRY_SCHEMA:
        raise RegistryError("unsupported experiment specification")
    if not all(str(value).strip() for value in (
            spec.experiment_id, spec.strategy_id, spec.strategy_version)):
        raise RegistryError("experiment identity is incomplete")
    if (not isinstance(spec.hypothesis_index, int)
            or isinstance(spec.hypothesis_index, bool) or not 1 <= spec.hypothesis_index <= 20):
        raise RegistryError("hypothesis index is invalid")
    if not isinstance(spec.variant_hashes, str):
        raise RegistryError("variant hashes must be canonical")
    variants = spec.variant_hashes.split(",") if spec.variant_hashes else []
    if len(set(variants)) != len(variants) or any(not _is_hash(v) for v in variants):
        raise RegistryError("invalid or duplicate variant provenance")
    if len(variants) + 1 > 20:
        raise RegistryError("variant family exceeds hypothesis budget")
    if spec.holdout_start is not None or spec.holdout_end is not None:
        try:
            start = datetime.date.fromisoformat(spec.holdout_start)
            end = datetime.date.fromisoformat(spec.holdout_end)
        except (ValueError, TypeError) as exc:
            raise RegistryError("holdout requires two ISO dates") from exc
        if start > end or start.isoformat() != spec.holdout_start or end.isoformat() != spec.holdout_end:
            raise RegistryError("invalid holdout period")
    try:
        alpha = Decimal(spec.adjusted_alpha)
    except (InvalidOperation, TypeError) as exc:
        raise RegistryError("adjusted alpha is invalid") from exc
    if not alpha.is_finite() or alpha <= 0 or alpha > Decimal("0.0025"):
        raise RegistryError("adjusted alpha exceeds the approved family-wise limit")
    if not all(_is_hash(value) for value in (
            spec.protocol_hash, spec.data_hash, spec.code_hash, spec.config_hash)):
        raise RegistryError("experiment provenance hashes are invalid")


def _events(connection, experiment_id):
    return connection.execute(
        """SELECT sequence, event_type, payload_json, recorded_at,
                  previous_hash, event_hash
           FROM experiment_events WHERE experiment_id = ? ORDER BY sequence""",
        (experiment_id,),
    ).fetchall()


def verify_chain(connection, experiment_id):
    previous = GENESIS_HASH
    rows = _events(connection, experiment_id)
    for unused_sequence, event_type, payload_json, recorded_at, previous_hash, event_hash in rows:
        if previous_hash != previous:
            raise RegistryError("experiment event chain is broken")
        expected = _event_hash(
            experiment_id, event_type, payload_json, recorded_at, previous_hash,
        )
        if event_hash != expected:
            raise RegistryError("experiment event hash mismatch")
        previous = event_hash
    return previous, len(rows)


def _check_period(connection, spec):
    # Caller holds the SQLite write lock. Registration spends the period even
    # if evaluation crashes or the experiment is subsequently rejected.
    if spec.holdout_start is None:
        return
    ids = connection.execute(
        "SELECT DISTINCT experiment_id FROM experiment_events").fetchall()
    for (other_id,) in ids:
        other = read_state(connection, other_id)
        if other.spec.holdout_start is None:
            if other.holdout_metrics_hash is not None:
                raise RegistryError("legacy holdout has no verifiable period")
            continue
        if (spec.holdout_start <= other.spec.holdout_end
                and other.spec.holdout_start <= spec.holdout_end):
            raise RegistryError("holdout period already reserved")


def _append(connection, experiment_id, event_type, payload, recorded_at):
    recorded_at = _timestamp(recorded_at)
    payload_json = _canonical(payload)
    connection.execute("BEGIN IMMEDIATE")
    try:
        if event_type == EventType.REGISTERED:
            spec = ExperimentSpec(**payload)
            _check_period(connection, spec)
            used = 1 + (len(spec.variant_hashes.split(",")) if spec.variant_hashes else 0)
            for (other_id,) in connection.execute(
                    "SELECT experiment_id FROM experiment_events WHERE event_type='REGISTERED'"):
                other = read_state(connection, other_id).spec
                used += 1 + (len(other.variant_hashes.split(",")) if other.variant_hashes else 0)
            if used > 20:
                raise RegistryError("variant family exceeds hypothesis budget")
        else:
            current = read_state(connection, experiment_id)
            if current.final_outcome is not None:
                raise RegistryError("finalized experiment is immutable")
            if event_type == EventType.FOLD_RECORDED and current.holdout_metrics_hash is not None:
                raise RegistryError("cannot add folds after holdout")
        previous, unused_count = verify_chain(connection, experiment_id)
        event_hash = _event_hash(
            experiment_id, event_type.value, payload_json, recorded_at, previous,
        )
        connection.execute(
            """INSERT INTO experiment_events(
                   experiment_id, event_type, payload_json, recorded_at,
                   previous_hash, event_hash
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (experiment_id, event_type.value, payload_json, recorded_at,
             previous, event_hash),
        )
        connection.execute("COMMIT")
        return event_hash
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise RegistryError("experiment event violates an immutable uniqueness rule") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise


def register_experiment(connection, spec, recorded_at):
    _validate_spec(spec)
    if _events(connection, spec.experiment_id):
        raise RegistryError("experiment ID is already registered")
    collision = connection.execute(
        """SELECT 1 FROM experiment_events
           WHERE event_type = ?
             AND json_extract(payload_json, '$.strategy_id') = ?
             AND json_extract(payload_json, '$.hypothesis_index') = ?
           LIMIT 1""",
        (EventType.REGISTERED.value, spec.strategy_id, spec.hypothesis_index),
    ).fetchone()
    if collision:
        raise RegistryError("strategy hypothesis index is already registered")
    payload = {field: getattr(spec, field) for field in spec._fields}
    return _append(connection, spec.experiment_id, EventType.REGISTERED, payload, recorded_at)


def read_state(connection, experiment_id):
    head, count = verify_chain(connection, experiment_id)
    rows = _events(connection, experiment_id)
    if not rows:
        raise RegistryError("experiment is not registered")
    first_type = rows[0][1]
    if first_type != EventType.REGISTERED.value:
        raise RegistryError("experiment registration is missing")
    spec = ExperimentSpec(**json.loads(rows[0][2]))
    _validate_spec(spec)
    folds = []
    holdout = None
    final_outcome = None
    final_metrics = None
    for unused_sequence, event_type, payload_json, unused_at, unused_previous, unused_hash in rows[1:]:
        payload = json.loads(payload_json)
        if event_type == EventType.FOLD_RECORDED.value:
            folds.append((payload["fold_id"], payload["metrics_hash"]))
        elif event_type == EventType.HOLDOUT_EVALUATED.value:
            if holdout is not None:
                raise RegistryError("holdout was evaluated more than once")
            holdout = payload["metrics_hash"]
        elif event_type == EventType.FINALIZED.value:
            if final_outcome is not None:
                raise RegistryError("experiment was finalized more than once")
            final_outcome = FinalOutcome(payload["outcome"])
            final_metrics = payload["metrics_hash"]
        else:
            raise RegistryError("unknown experiment event type")
    return ExperimentState(
        spec, tuple(folds), holdout, final_outcome, final_metrics, count, head,
    )


def record_fold(connection, experiment_id, fold_id, metrics_hash, recorded_at):
    state = read_state(connection, experiment_id)
    if state.final_outcome is not None:
        raise RegistryError("finalized experiment is immutable")
    if not str(fold_id).strip() or not _is_hash(metrics_hash):
        raise RegistryError("fold evidence is invalid")
    if str(fold_id) in {item[0] for item in state.folds}:
        raise RegistryError("fold is already recorded")
    return _append(connection, experiment_id, EventType.FOLD_RECORDED, {
        "fold_id": str(fold_id), "metrics_hash": metrics_hash,
    }, recorded_at)


def evaluate_holdout(connection, experiment_id, metrics_hash, recorded_at):
    state = read_state(connection, experiment_id)
    if state.final_outcome is not None:
        raise RegistryError("finalized experiment is immutable")
    if state.spec.holdout_start is None:
        raise RegistryError("development experiment has no reserved holdout")
    if state.holdout_metrics_hash is not None:
        raise RegistryError("holdout may be evaluated only once")
    if not state.folds:
        raise RegistryError("walk-forward folds must precede the holdout")
    if not _is_hash(metrics_hash):
        raise RegistryError("holdout metrics hash is invalid")
    return _append(connection, experiment_id, EventType.HOLDOUT_EVALUATED, {
        "metrics_hash": metrics_hash,
    }, recorded_at)


def finalize_experiment(connection, experiment_id, outcome, metrics_hash, recorded_at):
    state = read_state(connection, experiment_id)
    try:
        outcome = FinalOutcome(outcome)
    except ValueError as exc:
        raise RegistryError("final outcome is invalid") from exc
    if state.final_outcome is not None:
        raise RegistryError("experiment is already finalized")
    if not state.folds or not _is_hash(metrics_hash):
        raise RegistryError("final evidence is incomplete")
    if outcome == FinalOutcome.QUANT_GATE_PASS and (
            state.holdout_metrics_hash is None or state.spec.holdout_start is None):
        raise RegistryError("quantitative gate pass requires the one-time holdout")
    return _append(connection, experiment_id, EventType.FINALIZED, {
        "outcome": outcome.value, "metrics_hash": metrics_hash,
    }, recorded_at)


def record_development(connection, experiment_id, results):
    """Keep every development result, including rejects and missing folds."""
    read_state(connection, experiment_id)
    payload = _canonical(results)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    connection.execute("INSERT INTO development_results VALUES(?,?,?)",
                       (experiment_id, payload, digest))
    stored = connection.execute(
        "SELECT payload,digest FROM development_results WHERE experiment_id=?",
        (experiment_id,)).fetchone()
    if stored != (payload, digest):
        raise RegistryError("development results mismatch")
    return digest
