#!/usr/bin/env python3
"""One-shot, holdout-safe orchestration of a preregistered strategy experiment."""

import datetime
import hashlib
import json
from decimal import Decimal
from typing import NamedTuple


class QuantOrchestratorError(ValueError):
    pass


class QuantRunSpec(NamedTuple):
    experiment_id: str
    strategy_id: str
    strategy_version: str
    hypothesis_index: int
    sessions: tuple
    data_hash: str
    code_hash: str
    config_hash: str


class QuantRunResult(NamedTuple):
    plan: object
    evidence: object
    decision: object
    final_metrics_hash: str
    holdout_evaluated: bool
    aggregate: dict


def _hash(value):
    def convert(item):
        if isinstance(item, (datetime.date, datetime.datetime)):
            return item.isoformat()
        if isinstance(item, Decimal):
            return format(item, "f")
        if hasattr(item, "value") and isinstance(item.value, str):
            return item.value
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


def run(spec, series, connection, now, modules):
    hashes = (getattr(spec, "data_hash", None), getattr(spec, "code_hash", None),
              getattr(spec, "config_hash", None))
    if (not isinstance(spec, QuantRunSpec) or series.strategy_id != spec.strategy_id
            or not all(isinstance(value, str) and len(value) == 64 for value in hashes)):
        raise QuantOrchestratorError("quantitative run provenance is invalid")
    try:
        for value in hashes:
            int(value, 16)
    except ValueError as exc:
        raise QuantOrchestratorError("quantitative run hash is invalid") from exc
    plan = modules["validation"].build_walk_forward_plan(
        spec.sessions, modules["validation"].DEFAULT_SPEC, now,
    )
    experiment_spec = modules["experiment_registry"].ExperimentSpec(
        modules["experiment_registry"].REGISTRY_SCHEMA, spec.experiment_id,
        spec.strategy_id, spec.strategy_version, spec.hypothesis_index,
        plan.adjusted_alpha, plan.plan_id, spec.data_hash, spec.code_hash,
        spec.config_hash, variant_hashes=",".join(v.config_hash for v in series.neighboring_variants),
    )
    modules["experiment_registry"].register_experiment(
        connection, experiment_spec, now,
    )
    recorded = []
    folds = []
    missing_folds = []
    for fold in plan.folds:
        diagnostic = modules["quant_metrics"].fold_diagnostic(series, fold.test, fold.fold_id)
        if not diagnostic["fills"]:
            missing_folds.append(fold.fold_id)
        folds.append(diagnostic)
        metrics_hash = _hash(diagnostic)
        modules["experiment_registry"].record_fold(
            connection, spec.experiment_id, fold.fold_id, metrics_hash, now,
        )
        recorded.append((fold.fold_id, metrics_hash))
    oos = tuple(day for fold in plan.folds for day in fold.test)
    aggregate, report = modules["quant_metrics"].aggregate_development(
        series, oos, now, plan.adjusted_alpha, modules["bootstrap"], modules["certification"])
    stored = modules["experiment_registry"].read_state(connection, spec.experiment_id)
    results_hash = modules["experiment_registry"].record_development(
        connection, spec.experiment_id, {
            "aggregate": report, "folds": recorded, "missing": missing_folds,
            "metrics": folds,
        })
    all_recorded = bool(results_hash) and bool(recorded) and stored.spec == experiment_spec and stored.folds == tuple(recorded)
    development = modules["certification"].StrategyEvidence(
        modules["certification"].EVIDENCE_SCHEMA, spec.strategy_id,
        spec.strategy_version, spec.experiment_id, plan.plan_id,
        spec.data_hash, spec.code_hash, spec.config_hash, spec.hypothesis_index,
        plan.adjusted_alpha, (aggregate,) if aggregate else (), None, 0, all_recorded,
    )
    # Development only. No path to an official holdout before preregistered B3.
    evidence = development
    holdout_evaluated = False
    decision = modules["certification"].evaluate_strategy(evidence)
    final_metrics_hash = _hash({"evidence": evidence, "decision": decision, "results": results_hash})
    outcome = {
        modules["certification"].GateOutcome.QUANT_GATE_PASS:
            modules["experiment_registry"].FinalOutcome.QUANT_GATE_PASS,
        modules["certification"].GateOutcome.REJECT:
            modules["experiment_registry"].FinalOutcome.REJECT,
        modules["certification"].GateOutcome.INSUFFICIENT_EVIDENCE:
            modules["experiment_registry"].FinalOutcome.INSUFFICIENT_EVIDENCE,
    }[decision.outcome]
    modules["experiment_registry"].finalize_experiment(
        connection, spec.experiment_id, outcome, final_metrics_hash, now,
    )
    return QuantRunResult(
        plan, evidence, decision, final_metrics_hash, holdout_evaluated, report,
    )
