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
        spec.config_hash,
    )
    modules["experiment_registry"].register_experiment(
        connection, experiment_spec, now,
    )
    folds = []
    missing_folds = []
    for fold in plan.folds:
        built = modules["quant_metrics"].build_fold_evidence(
            series, fold.test, fold.fold_id, now,
            modules["bootstrap"], modules["certification"],
        )
        if built is None:
            missing_folds.append(fold.fold_id)
            metrics_hash = _hash({"fold_id": fold.fold_id, "status": "INSUFFICIENT_EVIDENCE"})
        else:
            metric, metrics_hash = built
            folds.append(metric)
        modules["experiment_registry"].record_fold(
            connection, spec.experiment_id, fold.fold_id, metrics_hash, now,
        )
    development = modules["certification"].StrategyEvidence(
        modules["certification"].EVIDENCE_SCHEMA, spec.strategy_id,
        spec.strategy_version, spec.experiment_id, plan.plan_id,
        spec.data_hash, spec.code_hash, spec.config_hash, spec.hypothesis_index,
        plan.adjusted_alpha, tuple(folds), None, 0, True,
    )
    decision = modules["certification"].evaluate_strategy(development)
    holdout = None
    holdout_evaluated = False
    if (not missing_folds
            and decision.outcome == modules["certification"].GateOutcome.INSUFFICIENT_EVIDENCE
            and tuple(reason.value for reason in decision.reasons) == ("HOLDOUT_NOT_EVALUATED",)):
        built = modules["quant_metrics"].build_fold_evidence(
            series, plan.holdout, "HOLDOUT", now,
            modules["bootstrap"], modules["certification"],
        )
        if built is not None:
            holdout, holdout_hash = built
            modules["experiment_registry"].evaluate_holdout(
                connection, spec.experiment_id, holdout_hash, now,
            )
            holdout_evaluated = True
    evidence = development._replace(
        holdout=holdout, holdout_evaluations=1 if holdout_evaluated else 0,
    )
    decision = modules["certification"].evaluate_strategy(evidence)
    final_metrics_hash = _hash({"evidence": evidence, "decision": decision})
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
        plan, evidence, decision, final_metrics_hash, holdout_evaluated,
    )
