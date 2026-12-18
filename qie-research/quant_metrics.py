#!/usr/bin/env python3
"""Derive certification metrics from immutable session-level net-R outcomes."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class QuantMetricsError(ValueError):
    pass


class VariantSeries(NamedTuple):
    variant_id: str
    config_hash: str
    outcomes: tuple


class EvaluationSeries(NamedTuple):
    strategy_id: str
    regime: str
    outcomes: tuple
    neighboring_variants: tuple


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise QuantMetricsError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise QuantMetricsError("%s is not finite" % name)
    return result


def _hash(value):
    def convert(item):
        if isinstance(item, datetime.datetime):
            return item.isoformat()
        if isinstance(item, tuple) and hasattr(item, "_fields"):
            return {field: convert(getattr(item, field)) for field in item._fields}
        if isinstance(item, (tuple, list)):
            return [convert(child) for child in item]
        if isinstance(item, dict):
            return {str(key): convert(child) for key, child in item.items()}
        return item
    return hashlib.sha256(json.dumps(
        convert(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _select(outcomes, session_dates, strategy_id):
    allowed = {day.isoformat() if isinstance(day, datetime.date) else str(day)
               for day in session_dates}
    selected = tuple(item for item in outcomes if item.session_id in allowed)
    if any(item.strategy_id != strategy_id for item in selected):
        raise QuantMetricsError("outcome strategy does not match evaluation")
    if len({item.session_id for item in selected}) != len(selected):
        raise QuantMetricsError("outcomes must be aggregated once per session")
    return selected


def _profit_factor(values):
    wins = sum((value for value in values if value > 0), Decimal(0))
    losses = abs(sum((value for value in values if value < 0), Decimal(0)))
    if losses == 0:
        return Decimal("999") if wins > 0 else Decimal(0)
    return wins / losses


def _max_drawdown(values):
    equity = peak = Decimal(0)
    maximum = Decimal(0)
    for value in values:
        equity += value
        peak = max(peak, equity)
        maximum = max(maximum, peak - equity)
    return maximum


def _stability(series, session_dates, maximum_dispersion_r=Decimal("0.25")):
    if len(series.neighboring_variants) < 2:
        return False
    means = []
    seen = set()
    for variant in series.neighboring_variants:
        if (not isinstance(variant, VariantSeries) or not variant.variant_id
                or variant.variant_id in seen or len(variant.config_hash) != 64):
            raise QuantMetricsError("parameter variant provenance is invalid")
        selected = _select(variant.outcomes, session_dates, series.strategy_id)
        if not selected:
            return False
        means.append(sum((_decimal(item.net_r, "variant net R") for item in selected),
                         Decimal(0)) / Decimal(len(selected)))
        seen.add(variant.variant_id)
    return min(means) > 0 and max(means) - min(means) <= maximum_dispersion_r


def fold_diagnostic(series, session_dates, fold_id):
    selected = _select(series.outcomes, session_dates, series.strategy_id)
    values = [_decimal(item.net_r, "net R") for item in selected]
    return dict(fold_id=fold_id, fills=len(values), outcomes_hash=_hash(selected),
                mean_r=str(sum(values) / len(values)) if values else None,
                profit_factor=str(_profit_factor(values)), drawdown=str(_max_drawdown(values)))


def aggregate_development(series, sessions, as_of, alpha, bootstrap, certification):
    """One OOS test. Never combine fold p-values or evaluate a holdout."""
    sessions = tuple(sessions)
    if not sessions or tuple(sorted(set(sessions))) != sessions:
        raise QuantMetricsError("OOS sessions must be sorted and disjoint")
    adjusted = _decimal(alpha, "adjusted alpha")
    if not 0 < adjusted <= Decimal("0.0025"):
        raise QuantMetricsError("invalid family correction")
    selected = _select(series.outcomes, sessions, series.strategy_id)
    if any(item.regime != series.regime for item in selected):
        raise QuantMetricsError("mixed OOS regimes")
    stats = dict(alpha=str(adjusted), sessions=len(sessions), fills=len(selected),
                 variants=[], session_hash=_hash([day.isoformat() for day in sessions]))
    paths = set()
    for variant in series.neighboring_variants:
        sample = _select(variant.outcomes, sessions, series.strategy_id)
        if any(o.regime != series.regime or o.available_at > as_of for o in sample):
            raise QuantMetricsError("invalid neighbor timing or regime")
        paths.add(tuple((o.session_id, _decimal(o.net_r, "neighbor R")) for o in sample))
        stats["variants"].append(dict(id=variant.variant_id, config=variant.config_hash,
                                      fills=len(sample), outcomes_hash=_hash(sample)))
    if len(selected) < bootstrap.DEFAULT_SPEC.minimum_cases:
        return None, stats
    values = [_decimal(item.net_r, "net R") for item in selected]
    costs = [_decimal(item.realized_cost_r, "realized cost R") for item in selected]
    if min(costs) < 0:
        raise QuantMetricsError("negative cost")
    # Keep empty sessions in the block calendar without counting them as fills.
    interval = bootstrap.session_interval(selected, sessions, as_of, adjusted)
    stressed = [v - c / 2 for v, c in zip(values, costs)]
    stressed_pf, stressed_dd = _profit_factor(stressed), _max_drawdown(stressed)
    spec = certification.DEFAULT_SPEC
    stress_pass = (sum(stressed) > 0 and stressed_pf >= Decimal(spec.minimum_profit_factor)
                   and stressed_dd <= Decimal(spec.maximum_drawdown_r))
    stats.update(interval=interval, stress_mean=str(sum(stressed) / len(stressed)),
                 stress_pf=str(stressed_pf), stress_dd=str(stressed_dd),
                 stress_pass=stress_pass, base_hash=_hash(selected))
    base = tuple((o.session_id, v) for o, v in zip(selected, values))
    stable = (len(paths) == len(series.neighboring_variants) and base not in paths
              and _stability(series, sessions))
    metric = certification.FoldEvidence(
        "aggregate-oos", len(values), str(sum(values) / len(values)),
        interval["lower"], interval["upper"], str(_profit_factor(values)),
        str(_max_drawdown(values)), stress_pass, stable)
    stats["metric"] = metric._asdict()
    return metric, stats
