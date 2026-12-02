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


def build_fold_evidence(series, session_dates, fold_id, as_of,
                        bootstrap_module, certification_module):
    if not isinstance(series, EvaluationSeries) or not fold_id:
        raise QuantMetricsError("evaluation series is invalid")
    selected = _select(series.outcomes, session_dates, series.strategy_id)
    if len(selected) < bootstrap_module.DEFAULT_SPEC.minimum_cases:
        return None
    result = bootstrap_module.block_bootstrap(
        selected, series.strategy_id, series.regime, as_of,
    )
    bootstrap_module.validate_bootstrap_result(result)
    values = [_decimal(item.net_r, "net R") for item in selected]
    metric = certification_module.FoldEvidence(
        str(fold_id), len(values),
        result.stressed_mean_net_r,
        result.ci_lower_net_r, result.ci_upper_net_r,
        format(_profit_factor(values), "f"), format(_max_drawdown(values), "f"),
        _decimal(result.ci_lower_net_r, "stressed CI lower") > 0,
        _stability(series, session_dates),
    )
    return metric, _hash({"metric": metric, "bootstrap": result})
