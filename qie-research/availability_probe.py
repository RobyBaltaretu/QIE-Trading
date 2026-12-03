#!/usr/bin/env python3
"""Empirical first-availability evidence for Alpaca IEX historical bars."""

import datetime
import hashlib
import json
import math
import os
import tempfile
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


SCHEMA = "qie.availability-evidence.v2"


class AvailabilityProbeError(ValueError):
    pass


class AvailabilityObservation(NamedTuple):
    symbol: str
    event_start: datetime.datetime
    timeframe_seconds: int
    polling_started_at: datetime.datetime
    last_absent_at: object
    first_present_at: datetime.datetime
    request_hash: str
    absent_response_hash: object
    present_response_hash: str


class AvailabilityEvidence(NamedTuple):
    schema_version: str
    status: str
    observations: tuple
    observation_count: int
    session_count: int
    symbol_count: int
    maximum_observed_delay_seconds: str
    model_delay_seconds: int
    minimum_observations: int
    minimum_sessions: int
    maximum_poll_gap_seconds: int
    safety_margin_seconds: int
    evidence_hash: str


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


def _hash(value):
    return hashlib.sha256(json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _validate_observation(item, maximum_poll_gap_seconds):
    if not isinstance(item, AvailabilityObservation):
        raise AvailabilityProbeError("availability observation is invalid")
    event_start = _utc(item.event_start)
    polling_started = _utc(item.polling_started_at)
    absent = _utc(item.last_absent_at)
    present = _utc(item.first_present_at)
    if (not item.symbol or not item.symbol.replace(".", "").isalnum()
            or event_start is None or polling_started is None
            or present is None
            or not isinstance(item.timeframe_seconds, int)
            or item.timeframe_seconds != 300
            or not all(_is_hash(value) for value in (
                item.request_hash, item.present_response_hash))):
        raise AvailabilityProbeError("availability observation provenance is invalid")
    event_end = event_start + datetime.timedelta(seconds=item.timeframe_seconds)
    if polling_started > event_end or present < event_end:
        raise AvailabilityProbeError("availability polling interval is not bounded")
    if item.last_absent_at is None:
        if item.absent_response_hash is not None:
            raise AvailabilityProbeError("first-present observation has invented absence")
    elif (absent is None or not _is_hash(item.absent_response_hash)
          or absent < polling_started or absent >= present
          or (present - absent).total_seconds() > maximum_poll_gap_seconds):
        raise AvailabilityProbeError("availability polling interval is not bounded")
    return Decimal(str((present - event_end).total_seconds()))


def build_evidence(observations, minimum_observations=100, minimum_sessions=5,
                   maximum_poll_gap_seconds=10, safety_margin_seconds=5):
    observations = tuple(observations)
    controls = (minimum_observations, minimum_sessions,
                maximum_poll_gap_seconds, safety_margin_seconds)
    if (not observations or any(not isinstance(value, int) or isinstance(value, bool)
                                or value < 1 for value in controls)):
        raise AvailabilityProbeError("availability evidence controls are invalid")
    identities = set()
    delays = []
    for item in observations:
        delay = _validate_observation(item, maximum_poll_gap_seconds)
        identity = (item.symbol, _utc(item.event_start))
        if identity in identities:
            raise AvailabilityProbeError("availability observation is duplicated")
        identities.add(identity)
        delays.append(delay)
    sessions = {_utc(item.event_start).date().isoformat() for item in observations}
    symbols = {item.symbol for item in observations}
    by_symbol = {symbol: [] for symbol in symbols}
    for item in observations:
        by_symbol[item.symbol].append(item)
    maximum_delay = max(delays)
    model_delay = int(math.ceil(float(maximum_delay))) + safety_margin_seconds
    if model_delay > 900:
        raise AvailabilityProbeError("observed availability delay exceeds model limit")
    qualified = all(
        len(items) >= minimum_observations
        and len({_utc(item.event_start).date() for item in items}) >= minimum_sessions
        for items in by_symbol.values()
    )
    status = "EMPIRICALLY_VERIFIED" if qualified else "INSUFFICIENT_EVIDENCE"
    projection = {
        "schema_version": SCHEMA, "status": status,
        "observations": observations,
        "observation_count": len(observations), "session_count": len(sessions),
        "symbol_count": len(symbols),
        "maximum_observed_delay_seconds": format(maximum_delay, "f"),
        "model_delay_seconds": model_delay,
        "minimum_observations": minimum_observations,
        "minimum_sessions": minimum_sessions,
        "maximum_poll_gap_seconds": maximum_poll_gap_seconds,
        "safety_margin_seconds": safety_margin_seconds,
    }
    return AvailabilityEvidence(
        SCHEMA, status, observations, len(observations), len(sessions),
        len(symbols), format(maximum_delay, "f"), model_delay,
        minimum_observations, minimum_sessions, maximum_poll_gap_seconds,
        safety_margin_seconds, _hash(projection),
    )


def validate_evidence(evidence):
    if not isinstance(evidence, AvailabilityEvidence) or evidence.schema_version != SCHEMA:
        raise AvailabilityProbeError("unsupported availability evidence")
    rebuilt = build_evidence(
        evidence.observations, evidence.minimum_observations,
        evidence.minimum_sessions, evidence.maximum_poll_gap_seconds,
        evidence.safety_margin_seconds,
    )
    if rebuilt != evidence:
        raise AvailabilityProbeError("availability evidence integrity check failed")
    return True


def to_dataset_model(evidence, dataset_module):
    validate_evidence(evidence)
    verified = evidence.status == "EMPIRICALLY_VERIFIED"
    return dataset_module.AvailabilityModel(
        "qie.bar-end-delay.v1", evidence.model_delay_seconds,
        "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", verified,
        evidence.evidence_hash if verified else None,
    )


def persist(root, evidence):
    validate_evidence(evidence)
    root = os.path.abspath(os.fspath(root))
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, "availability-" + evidence.evidence_hash + ".json")
    if os.path.exists(path):
        raise AvailabilityProbeError("availability evidence already exists")
    payload = json.dumps(
        _jsonable(evidence), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(prefix=".qie-availability-", dir=root)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    except Exception:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return path


def load(path):
    path = os.path.abspath(os.fspath(path))
    try:
        with open(path, "rb") as source:
            raw = json.loads(source.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AvailabilityProbeError("availability evidence is unreadable") from exc
    if not isinstance(raw, dict) or set(raw) != set(AvailabilityEvidence._fields):
        raise AvailabilityProbeError("availability evidence shape is invalid")
    observations = []
    for item in raw["observations"]:
        if not isinstance(item, dict) or set(item) != set(AvailabilityObservation._fields):
            raise AvailabilityProbeError("availability observation shape is invalid")
        for field in ("event_start", "polling_started_at", "last_absent_at",
                      "first_present_at"):
            if field == "last_absent_at" and item[field] is None:
                continue
            try:
                item[field] = datetime.datetime.fromisoformat(item[field])
            except (TypeError, ValueError) as exc:
                raise AvailabilityProbeError("availability timestamp is invalid") from exc
        observations.append(AvailabilityObservation(**item))
    raw["observations"] = tuple(observations)
    evidence = AvailabilityEvidence(**raw)
    validate_evidence(evidence)
    if os.path.basename(path) != "availability-" + evidence.evidence_hash + ".json":
        raise AvailabilityProbeError("availability evidence filename is invalid")
    return evidence
