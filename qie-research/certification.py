#!/usr/bin/env python3
"""Evidence gates for QIE strategy research.

A quantitative gate pass is not a profitability claim and does not authorize
paper or live trading.
"""

from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


EVIDENCE_SCHEMA = "qie.strategy-evidence.v1"


class CertificationError(ValueError):
    pass


class GateOutcome(str, Enum):
    REJECT = "REJECT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    QUANT_GATE_PASS = "QUANT_GATE_PASS"


class GateReason(str, Enum):
    OK = "OK"
    PROVENANCE_INVALID = "PROVENANCE_INVALID"
    MULTIPLE_TESTING_INVALID = "MULTIPLE_TESTING_INVALID"
    NEGATIVE_RESULTS_MISSING = "NEGATIVE_RESULTS_MISSING"
    FOLDS_MISSING = "FOLDS_MISSING"
    HOLDOUT_NOT_EVALUATED = "HOLDOUT_NOT_EVALUATED"
    HOLDOUT_REUSED = "HOLDOUT_REUSED"
    EFFECTIVE_SAMPLE_TOO_SMALL = "EFFECTIVE_SAMPLE_TOO_SMALL"
    EXPECTANCY_NOT_POSITIVE = "EXPECTANCY_NOT_POSITIVE"
    CONFIDENCE_INTERVAL_NOT_POSITIVE = "CONFIDENCE_INTERVAL_NOT_POSITIVE"
    PROFIT_FACTOR_TOO_LOW = "PROFIT_FACTOR_TOO_LOW"
    DRAWDOWN_TOO_HIGH = "DRAWDOWN_TOO_HIGH"
    COST_STRESS_FAILED = "COST_STRESS_FAILED"
    PARAMETERS_UNSTABLE = "PARAMETERS_UNSTABLE"


class FoldEvidence(NamedTuple):
    fold_id: str
    effective_trades: int
    net_expectancy_r: str
    ci_lower_r: str
    ci_upper_r: str
    profit_factor: str
    max_drawdown_r: str
    cost_stress_pass: bool
    parameter_stability_pass: bool


class StrategyEvidence(NamedTuple):
    schema_version: str
    strategy_id: str
    strategy_version: str
    experiment_id: str
    protocol_hash: str
    data_hash: str
    code_hash: str
    config_hash: str
    hypothesis_index: int
    adjusted_alpha: str
    folds: tuple
    holdout: object
    holdout_evaluations: int
    negative_results_recorded: bool


class CertificationSpec(NamedTuple):
    minimum_effective_trades: int
    minimum_profit_factor: str
    maximum_drawdown_r: str
    required_adjusted_alpha: str
    require_every_fold: bool


class GateDecision(NamedTuple):
    outcome: GateOutcome
    reasons: tuple
    strategy_id: str
    total_effective_trades: int
    worst_ci_lower_r: object
    minimum_profit_factor: object
    maximum_drawdown_r: object
    quantitative_gate_passed: bool
    paper_authorized: bool
    live_authorized: bool


DEFAULT_SPEC = CertificationSpec(
    minimum_effective_trades=300,
    minimum_profit_factor="1.3",
    maximum_drawdown_r="10",
    required_adjusted_alpha="0.0025",
    require_every_fold=True,
)


def _decimal(value, name):
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError) as exc:
        raise CertificationError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise CertificationError("%s is not finite" % name)
    return result


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _validate_metric(metric):
    if not isinstance(metric, FoldEvidence) or not str(metric.fold_id).strip():
        raise CertificationError("fold evidence is invalid")
    if (not isinstance(metric.effective_trades, int)
            or isinstance(metric.effective_trades, bool)
            or metric.effective_trades < 0
            or not isinstance(metric.cost_stress_pass, bool)
            or not isinstance(metric.parameter_stability_pass, bool)):
        raise CertificationError("fold evidence types are invalid")
    expectancy = _decimal(metric.net_expectancy_r, "expectancy")
    lower = _decimal(metric.ci_lower_r, "CI lower")
    upper = _decimal(metric.ci_upper_r, "CI upper")
    profit_factor = _decimal(metric.profit_factor, "profit factor")
    drawdown = _decimal(metric.max_drawdown_r, "drawdown")
    if lower > expectancy or expectancy > upper or profit_factor < 0 or drawdown < 0:
        raise CertificationError("fold evidence geometry is invalid")
    return expectancy, lower, upper, profit_factor, drawdown


def _validate_spec(spec):
    if not isinstance(spec, CertificationSpec):
        raise CertificationError("certification spec is invalid")
    if (not isinstance(spec.minimum_effective_trades, int)
            or isinstance(spec.minimum_effective_trades, bool)
            or spec.minimum_effective_trades < 1
            or not isinstance(spec.require_every_fold, bool)):
        raise CertificationError("certification spec types are invalid")
    minimum_pf = _decimal(spec.minimum_profit_factor, "minimum profit factor")
    maximum_drawdown = _decimal(spec.maximum_drawdown_r, "maximum drawdown")
    required_alpha = _decimal(spec.required_adjusted_alpha, "required adjusted alpha")
    if minimum_pf <= 1 or maximum_drawdown <= 0 or required_alpha <= 0 or required_alpha >= 1:
        raise CertificationError("certification spec thresholds are invalid")
    return required_alpha


def _metric_failures(metric, spec):
    expectancy, lower, unused_upper, profit_factor, drawdown = _validate_metric(metric)
    failures = []
    if expectancy <= 0:
        failures.append(GateReason.EXPECTANCY_NOT_POSITIVE)
    if lower <= 0:
        failures.append(GateReason.CONFIDENCE_INTERVAL_NOT_POSITIVE)
    if profit_factor < _decimal(spec.minimum_profit_factor, "minimum profit factor"):
        failures.append(GateReason.PROFIT_FACTOR_TOO_LOW)
    if drawdown > _decimal(spec.maximum_drawdown_r, "maximum drawdown"):
        failures.append(GateReason.DRAWDOWN_TOO_HIGH)
    if not metric.cost_stress_pass:
        failures.append(GateReason.COST_STRESS_FAILED)
    if not metric.parameter_stability_pass:
        failures.append(GateReason.PARAMETERS_UNSTABLE)
    return failures


def evaluate_strategy(evidence, spec=DEFAULT_SPEC):
    required_alpha = _validate_spec(spec)
    if not isinstance(evidence, StrategyEvidence) or evidence.schema_version != EVIDENCE_SCHEMA:
        raise CertificationError("unsupported strategy evidence")
    if not all(str(value).strip() for value in (
            evidence.strategy_id, evidence.strategy_version, evidence.experiment_id)):
        raise CertificationError("strategy evidence identity is incomplete")
    if not all(_is_hash(value) for value in (
            evidence.protocol_hash, evidence.data_hash, evidence.code_hash, evidence.config_hash)):
        raise CertificationError(GateReason.PROVENANCE_INVALID.value)
    if (not isinstance(evidence.hypothesis_index, int)
            or isinstance(evidence.hypothesis_index, bool)
            or not 1 <= evidence.hypothesis_index <= 20):
        raise CertificationError("hypothesis index is invalid")
    adjusted = _decimal(evidence.adjusted_alpha, "adjusted alpha")
    if adjusted <= 0 or adjusted > required_alpha:
        return GateDecision(
            GateOutcome.REJECT, (GateReason.MULTIPLE_TESTING_INVALID,),
            evidence.strategy_id, 0, None, None, None, False, False, False,
        )
    if not isinstance(evidence.negative_results_recorded, bool):
        raise CertificationError("negative-results flag is invalid")
    if not isinstance(evidence.folds, tuple):
        raise CertificationError("folds must be an immutable tuple")
    if not evidence.folds:
        return GateDecision(
            GateOutcome.INSUFFICIENT_EVIDENCE, (GateReason.FOLDS_MISSING,),
            evidence.strategy_id, 0, None, None, None, False, False, False,
        )
    for metric in evidence.folds:
        _validate_metric(metric)
    fold_failures = []
    for metric in evidence.folds:
        fold_failures.extend(_metric_failures(metric, spec))
    fold_failures = tuple(dict.fromkeys(fold_failures))
    if fold_failures:
        parsed_folds = [_validate_metric(metric) for metric in evidence.folds]
        return GateDecision(
            GateOutcome.REJECT, fold_failures, evidence.strategy_id,
            sum(metric.effective_trades for metric in evidence.folds),
            min(values[1] for values in parsed_folds),
            min(values[3] for values in parsed_folds),
            max(values[4] for values in parsed_folds), False, False, False,
        )
    if evidence.holdout is None:
        reasons = [GateReason.HOLDOUT_NOT_EVALUATED]
        if sum(m.effective_trades for m in evidence.folds) < spec.minimum_effective_trades:
            reasons.append(GateReason.EFFECTIVE_SAMPLE_TOO_SMALL)
        if not evidence.negative_results_recorded:
            reasons.append(GateReason.NEGATIVE_RESULTS_MISSING)
        return GateDecision(
            GateOutcome.INSUFFICIENT_EVIDENCE, tuple(reasons),
            evidence.strategy_id,
            sum(metric.effective_trades for metric in evidence.folds),
            None, None, None, False, False, False,
        )
    if (not isinstance(evidence.holdout_evaluations, int)
            or isinstance(evidence.holdout_evaluations, bool)
            or evidence.holdout_evaluations < 0):
        raise CertificationError("holdout evaluation count is invalid")
    if evidence.holdout_evaluations != 1:
        return GateDecision(
            GateOutcome.REJECT, (GateReason.HOLDOUT_REUSED,), evidence.strategy_id,
            sum(metric.effective_trades for metric in evidence.folds),
            None, None, None, False, False, False,
        )
    metrics = tuple(evidence.folds) + (evidence.holdout,)
    parsed = [_validate_metric(metric) for metric in metrics]
    total_effective = sum(metric.effective_trades for metric in metrics)
    worst_lower = min(values[1] for values in parsed)
    minimum_pf = min(values[3] for values in parsed)
    maximum_drawdown = max(values[4] for values in parsed)
    reasons = []
    if total_effective < spec.minimum_effective_trades:
        reasons.append(GateReason.EFFECTIVE_SAMPLE_TOO_SMALL)
    if not evidence.negative_results_recorded:
        reasons.append(GateReason.NEGATIVE_RESULTS_MISSING)
    metric_failures = [_metric_failures(metric, spec) for metric in metrics]
    if spec.require_every_fold:
        for failures in metric_failures:
            reasons.extend(failures)
    else:
        reasons.extend(_metric_failures(evidence.holdout, spec))
    reasons = tuple(dict.fromkeys(reasons))
    rejection_reasons = {
        GateReason.EXPECTANCY_NOT_POSITIVE,
        GateReason.CONFIDENCE_INTERVAL_NOT_POSITIVE,
        GateReason.PROFIT_FACTOR_TOO_LOW,
        GateReason.DRAWDOWN_TOO_HIGH,
        GateReason.COST_STRESS_FAILED,
        GateReason.PARAMETERS_UNSTABLE,
    }
    if any(reason in rejection_reasons for reason in reasons):
        outcome = GateOutcome.REJECT
    elif reasons:
        outcome = GateOutcome.INSUFFICIENT_EVIDENCE
    else:
        outcome = GateOutcome.QUANT_GATE_PASS
        reasons = (GateReason.OK,)
    return GateDecision(
        outcome, reasons, evidence.strategy_id, total_effective, worst_lower,
        minimum_pf, maximum_drawdown, outcome == GateOutcome.QUANT_GATE_PASS,
        False, False,
    )
