#!/usr/bin/env python3
"""Session block bootstrap for QIE uncertainty analysis, not prediction."""

import datetime
import hashlib
import json
import math
import random
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


BOOTSTRAP_SCHEMA = "qie.block-bootstrap.v1"


class BootstrapError(ValueError):
    pass


class TradeOutcome(NamedTuple):
    session_id: str
    available_at: datetime.datetime
    strategy_id: str
    regime: str
    net_r: str
    evidence_hash: str
    realized_cost_r: object = None


class BootstrapSpec(NamedTuple):
    version: str
    resamples: int
    block_length: int
    confidence_level: str
    minimum_cases: int
    seed: int
    extra_cost_r: str


class BootstrapResult(NamedTuple):
    schema_version: str
    spec_version: str
    strategy_id: str
    regime: str
    as_of: datetime.datetime
    case_count: int
    block_length: int
    resamples: int
    observed_mean_net_r: str
    stressed_mean_net_r: str
    ci_lower_net_r: str
    ci_upper_net_r: str
    probability_mean_positive: str
    cases_hash: str
    result_hash: str


DEFAULT_SPEC = BootstrapSpec(
    version="qie.session-block-bootstrap.v1",
    resamples=5000,
    block_length=5,
    confidence_level="0.95",
    minimum_cases=30,
    seed=19,
    extra_cost_r="0.05",
)


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise BootstrapError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise BootstrapError("%s is not finite" % name)
    return result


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


def _hash(value):
    def convert(item):
        if isinstance(item, datetime.datetime):
            return item.isoformat()
        if isinstance(item, tuple) and hasattr(item, "_fields"):
            return {key: convert(getattr(item, key)) for key in item._fields}
        if isinstance(item, (tuple, list)):
            return [convert(part) for part in item]
        if isinstance(item, dict):
            return {str(key): convert(part) for key, part in item.items()}
        return item
    return hashlib.sha256(json.dumps(
        convert(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _format(value):
    return format(value.quantize(Decimal("0.000001")), "f")


def _quantile(sorted_values, probability):
    if not sorted_values:
        raise BootstrapError("quantile input is empty")
    position = probability * (len(sorted_values) - 1)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return sorted_values[lower]
    weight = Decimal(str(position - lower))
    return sorted_values[lower] * (Decimal(1) - weight) + sorted_values[upper] * weight


def _validate_spec(spec):
    if not isinstance(spec, BootstrapSpec) or spec.version != DEFAULT_SPEC.version:
        raise BootstrapError("unsupported bootstrap specification")
    if (not isinstance(spec.resamples, int) or isinstance(spec.resamples, bool)
            or not 100 <= spec.resamples <= 100000
            or not isinstance(spec.block_length, int) or isinstance(spec.block_length, bool)
            or spec.block_length < 2
            or not isinstance(spec.minimum_cases, int) or isinstance(spec.minimum_cases, bool)
            or spec.minimum_cases < 20
            or not isinstance(spec.seed, int) or isinstance(spec.seed, bool)):
        raise BootstrapError("bootstrap integer controls are invalid")
    confidence = _decimal(spec.confidence_level, "confidence level")
    extra_cost = _decimal(spec.extra_cost_r, "extra cost")
    if confidence < Decimal("0.8") or confidence >= 1 or extra_cost < 0:
        raise BootstrapError("bootstrap confidence or cost is invalid")
    return confidence, extra_cost


def block_bootstrap(outcomes, strategy_id, regime, as_of, spec=DEFAULT_SPEC):
    confidence, extra_cost = _validate_spec(spec)
    as_of = _utc(as_of)
    outcomes = tuple(outcomes)
    if as_of is None or not str(strategy_id).strip() or not str(regime).strip():
        raise BootstrapError("bootstrap query is invalid")
    seen = set()
    previous_available = None
    selected = []
    for outcome in outcomes:
        if not isinstance(outcome, TradeOutcome) or not str(outcome.session_id).strip():
            raise BootstrapError("trade outcome is invalid")
        available = _utc(outcome.available_at)
        if available is None or available > as_of:
            raise BootstrapError("trade outcome is not point-in-time")
        if previous_available is not None and available < previous_available:
            raise BootstrapError("trade outcomes are reordered")
        if outcome.session_id in seen or not _is_hash(outcome.evidence_hash):
            raise BootstrapError("trade outcome is duplicate or lacks provenance")
        seen.add(outcome.session_id)
        previous_available = available
        net_r = _decimal(outcome.net_r, "net R")
        if outcome.strategy_id == strategy_id and outcome.regime == regime:
            selected.append((outcome, net_r))
    if len(selected) < spec.minimum_cases:
        raise BootstrapError("insufficient similar cases for block bootstrap")
    if spec.block_length > len(selected):
        raise BootstrapError("block length exceeds similar-case count")
    values = [value for unused_outcome, value in selected]
    observed = sum(values) / Decimal(len(values))
    stressed_values = [value - extra_cost for value in values]
    rng = random.Random(spec.seed)
    means = []
    for unused_iteration in range(spec.resamples):
        sample = []
        while len(sample) < len(stressed_values):
            start = rng.randrange(0, len(stressed_values) - spec.block_length + 1)
            sample.extend(stressed_values[start:start + spec.block_length])
        sample = sample[:len(stressed_values)]
        means.append(sum(sample) / Decimal(len(sample)))
    means.sort()
    tail = (Decimal(1) - confidence) / Decimal(2)
    lower = _quantile(means, float(tail))
    upper = _quantile(means, float(Decimal(1) - tail))
    positive = Decimal(sum(value > 0 for value in means)) / Decimal(len(means))
    cases = tuple(outcome for outcome, unused_value in selected)
    cases_hash = _hash(cases)
    projection = {
        "schema_version": BOOTSTRAP_SCHEMA,
        "spec_version": spec.version,
        "strategy_id": strategy_id,
        "regime": regime,
        "as_of": as_of,
        "case_count": len(cases),
        "block_length": spec.block_length,
        "resamples": spec.resamples,
        "observed_mean_net_r": _format(observed),
        "stressed_mean_net_r": _format(observed - extra_cost),
        "ci_lower_net_r": _format(lower),
        "ci_upper_net_r": _format(upper),
        "probability_mean_positive": _format(positive),
        "cases_hash": cases_hash,
    }
    return BootstrapResult(*projection.values(), _hash(projection))


def validate_bootstrap_result(result):
    if not isinstance(result, BootstrapResult) or result.schema_version != BOOTSTRAP_SCHEMA:
        raise BootstrapError("unsupported bootstrap result")
    projection = {field: getattr(result, field) for field in result._fields[:-1]}
    if result.result_hash != _hash(projection) or not _is_hash(result.cases_hash):
        raise BootstrapError("bootstrap result hash mismatch")
    if _decimal(result.ci_lower_net_r, "CI lower") > _decimal(result.ci_upper_net_r, "CI upper"):
        raise BootstrapError("bootstrap interval is invalid")
    probability = _decimal(result.probability_mean_positive, "positive probability")
    if probability < 0 or probability > 1:
        raise BootstrapError("bootstrap probability is invalid")
    return True


def session_interval(outcomes, sessions, as_of, alpha):
    """Circular session blocks, ratio of net R to fills, equal-tail quantiles."""
    spec = DEFAULT_SPEC
    alpha = _decimal(alpha, "tail probability")
    if not 0 < alpha < Decimal("0.5") or alpha * spec.resamples < 10:
        raise BootstrapError("insufficient bootstrap resolution for alpha")
    days = [d.isoformat() for d in sessions]
    if days != sorted(set(days)) or len(outcomes) < spec.minimum_cases or _utc(as_of) is None:
        raise BootstrapError("invalid OOS calendar or sample")
    by_day = {}
    for item in outcomes:
        if (not isinstance(item, TradeOutcome) or not _is_hash(item.evidence_hash)
                or _utc(item.available_at) is None or item.available_at > as_of
                or item.session_id in by_day):
            raise BootstrapError("invalid OOS observation")
        by_day[item.session_id] = _decimal(item.net_r, "net R")
    if not set(by_day).issubset(days) or list(by_day) != sorted(by_day):
        raise BootstrapError("unexpected or reordered OOS session")
    n, size = len(days), spec.block_length
    blocks, remainder = divmod(n, size)
    rng = random.Random(spec.seed)
    # Precompute each circular block. Arithmetic remains decimal throughout.
    circular = days + days

    def table(length):
        rows = []
        for i in range(n):
            sample = [by_day[d] for d in circular[i:i + length] if d in by_day]
            rows.append((sum(sample, Decimal(0)), len(sample)))
        return rows
    full = table(size)
    tail = table(remainder) if remainder else None
    means = []
    for _ in range(spec.resamples):
        sample = rng.choices(full, k=blocks)
        if tail:
            sample.append(rng.choice(tail))
        totals, counts = zip(*sample)
        count = sum(counts)
        if not count:
            raise BootstrapError("resample has no executed trades")
        means.append(sum(totals) / count)
    means.sort()
    return dict(lower=str(_quantile(means, float(alpha))),
                upper=str(_quantile(means, float(1 - alpha))),
                resamples=spec.resamples, block_length=size, seed=spec.seed,
                alpha=str(alpha), method="circular-session-ratio-v1")
