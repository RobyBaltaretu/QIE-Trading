#!/usr/bin/env python3
"""Frozen temporal validation protocol for QIE quantitative research."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


WALK_FORWARD_SCHEMA = "qie.walk-forward-plan.v1"


class ValidationProtocolError(ValueError):
    pass


class WalkForwardSpec(NamedTuple):
    train_sessions: int
    purge_sessions: int
    validation_sessions: int
    embargo_sessions: int
    test_sessions: int
    step_sessions: int
    holdout_sessions: int
    expanding_train: bool
    familywise_alpha: str
    max_hypotheses: int


class WalkForwardFold(NamedTuple):
    fold_id: str
    train: tuple
    purge: tuple
    validation: tuple
    embargo: tuple
    test: tuple


class WalkForwardPlan(NamedTuple):
    schema_version: str
    plan_id: str
    created_at: datetime.datetime
    spec: WalkForwardSpec
    folds: tuple
    holdout: tuple
    development_hash: str
    holdout_hash: str
    adjusted_alpha: str


def _jsonable(value):
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def canonical_hash(value):
    payload = json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _validate_spec(spec):
    if not isinstance(spec, WalkForwardSpec):
        raise ValidationProtocolError("walk-forward spec is missing")
    positive = (
        spec.train_sessions, spec.validation_sessions, spec.test_sessions,
        spec.step_sessions, spec.holdout_sessions, spec.max_hypotheses,
    )
    nonnegative = (spec.purge_sessions, spec.embargo_sessions)
    if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in positive):
        raise ValidationProtocolError("positive session counts are required")
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in nonnegative):
        raise ValidationProtocolError("purge and embargo counts cannot be negative")
    if not isinstance(spec.expanding_train, bool):
        raise ValidationProtocolError("expanding_train must be boolean")
    try:
        alpha = Decimal(spec.familywise_alpha)
    except (InvalidOperation, TypeError) as exc:
        raise ValidationProtocolError("familywise alpha is invalid") from exc
    if not alpha.is_finite() or not Decimal("0") < alpha < Decimal("1"):
        raise ValidationProtocolError("familywise alpha must be between zero and one")
    return alpha


def _validate_sessions(sessions):
    sessions = tuple(sessions)
    if not sessions or any(not isinstance(day, datetime.date) or isinstance(day, datetime.datetime)
                           for day in sessions):
        raise ValidationProtocolError("sessions must contain date values")
    if tuple(sorted(sessions)) != sessions or len(set(sessions)) != len(sessions):
        raise ValidationProtocolError("sessions must be unique and strictly ordered")
    return sessions


def _assert_disjoint(fold):
    groups = (fold.train, fold.purge, fold.validation, fold.embargo, fold.test)
    union = set()
    for group in groups:
        if union.intersection(group):
            raise ValidationProtocolError("walk-forward fold overlaps")
        union.update(group)


def build_walk_forward_plan(sessions, spec, created_at):
    sessions = _validate_sessions(sessions)
    alpha = _validate_spec(spec)
    if (not isinstance(created_at, datetime.datetime) or created_at.tzinfo is None
            or created_at.utcoffset() is None):
        raise ValidationProtocolError("created_at must be timezone-aware")
    minimum_development = (
        spec.train_sessions + spec.purge_sessions + spec.validation_sessions
        + spec.embargo_sessions + spec.test_sessions
    )
    if len(sessions) < minimum_development + spec.holdout_sessions:
        raise ValidationProtocolError("insufficient sessions for one fold and holdout")
    development = sessions[:-spec.holdout_sessions]
    holdout = sessions[-spec.holdout_sessions:]
    folds = []
    train_end = spec.train_sessions
    while True:
        purge_end = train_end + spec.purge_sessions
        validation_end = purge_end + spec.validation_sessions
        embargo_end = validation_end + spec.embargo_sessions
        test_end = embargo_end + spec.test_sessions
        if test_end > len(development):
            break
        train_start = 0 if spec.expanding_train else train_end - spec.train_sessions
        train = development[train_start:train_end]
        purge = development[train_end:purge_end]
        validation = development[purge_end:validation_end]
        embargo = development[validation_end:embargo_end]
        test = development[embargo_end:test_end]
        fold_payload = {
            "train": train,
            "purge": purge,
            "validation": validation,
            "embargo": embargo,
            "test": test,
        }
        fold = WalkForwardFold(
            canonical_hash(fold_payload), train, purge, validation, embargo, test,
        )
        _assert_disjoint(fold)
        folds.append(fold)
        train_end += spec.step_sessions
    if not folds:
        raise ValidationProtocolError("walk-forward spec produced no folds")
    used = set()
    for fold in folds:
        used.update(fold.train + fold.purge + fold.validation + fold.embargo + fold.test)
    if used.intersection(holdout):
        raise ValidationProtocolError("holdout leaked into development folds")
    adjusted = alpha / Decimal(spec.max_hypotheses)
    development_hash = canonical_hash(development)
    holdout_hash = canonical_hash(holdout)
    plan_id = canonical_hash({
        "spec": spec,
        "development_hash": development_hash,
        "holdout_hash": holdout_hash,
        "folds": tuple(fold.fold_id for fold in folds),
    })
    return WalkForwardPlan(
        WALK_FORWARD_SCHEMA, plan_id,
        created_at.astimezone(datetime.timezone.utc), spec, tuple(folds), holdout,
        development_hash, holdout_hash, str(adjusted),
    )


def validate_walk_forward_plan(plan, sessions):
    if not isinstance(plan, WalkForwardPlan) or plan.schema_version != WALK_FORWARD_SCHEMA:
        raise ValidationProtocolError("unsupported walk-forward plan")
    rebuilt = build_walk_forward_plan(sessions, plan.spec, plan.created_at)
    if rebuilt != plan:
        raise ValidationProtocolError("walk-forward plan does not match its sessions and spec")
    return True


DEFAULT_SPEC = WalkForwardSpec(
    train_sessions=252,
    purge_sessions=5,
    validation_sessions=63,
    embargo_sessions=5,
    test_sessions=63,
    step_sessions=63,
    holdout_sessions=126,
    expanding_train=True,
    familywise_alpha="0.05",
    max_hypotheses=20,
)
