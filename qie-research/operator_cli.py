#!/usr/bin/env python3
"""Local QIE research data operator; never certifies unverified data."""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import time


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load(path, name):
    location = os.path.join(ROOT, path, name + ".py")
    spec = importlib.util.spec_from_file_location("qie_research_operator_" + name, location)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _timestamp(value):
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValueError("timestamp must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware ISO-8601")
    return parsed.astimezone(datetime.timezone.utc)


def default_dataset_root(environment=None):
    environment = os.environ if environment is None else environment
    base = environment.get("LOCALAPPDATA")
    if not base:
        raise ValueError("LOCALAPPDATA is unavailable")
    return os.path.join(base, "QIE", "datasets")


def default_evidence_root(environment=None):
    environment = os.environ if environment is None else environment
    base = environment.get("LOCALAPPDATA")
    if not base:
        raise ValueError("LOCALAPPDATA is unavailable")
    return os.path.join(base, "QIE", "evidence")


def default_runtime_root(environment=None):
    environment = os.environ if environment is None else environment
    base = environment.get("LOCALAPPDATA")
    if not base:
        raise ValueError("LOCALAPPDATA is unavailable")
    return os.path.join(base, "QIE", "runtime")


def _readiness_connection(modules, runtime_root):
    os.makedirs(runtime_root, exist_ok=True)
    return modules["readiness_registry"].connect(
        os.path.join(runtime_root, "readiness.sqlite3"),
    )


def _trade_outcomes(rows, strategy_id, regime, bootstrap_module):
    result = []
    if not isinstance(rows, list):
        raise ValueError("outcomes must be a JSON array")
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
                "session_id", "available_at", "net_r", "evidence_hash"}:
            raise ValueError("outcome JSON shape is invalid")
        result.append(bootstrap_module.TradeOutcome(
            str(row["session_id"]), _timestamp(row["available_at"]), strategy_id,
            regime, str(row["net_r"]), str(row["evidence_hash"]),
        ))
    return tuple(result)


def _evaluation_series(raw, modules):
    required = {"experiment_id", "strategy_id", "strategy_version",
                "hypothesis_index", "sessions", "regime", "outcomes",
                "neighboring_variants"}
    if not isinstance(raw, dict) or set(raw) != required:
        raise ValueError("experiment JSON shape is invalid")
    strategy_id, regime = str(raw["strategy_id"]), str(raw["regime"])
    outcomes = _trade_outcomes(raw["outcomes"], strategy_id, regime, modules["bootstrap"])
    variants = []
    for item in raw["neighboring_variants"]:
        if not isinstance(item, dict) or set(item) != {"variant_id", "config_hash", "outcomes"}:
            raise ValueError("variant JSON shape is invalid")
        variants.append(modules["quant_metrics"].VariantSeries(
            str(item["variant_id"]), str(item["config_hash"]),
            _trade_outcomes(item["outcomes"], strategy_id, regime, modules["bootstrap"]),
        ))
    try:
        sessions = tuple(datetime.date.fromisoformat(value) for value in raw["sessions"])
    except (TypeError, ValueError) as exc:
        raise ValueError("experiment sessions are invalid") from exc
    series = modules["quant_metrics"].EvaluationSeries(
        strategy_id, regime, outcomes, tuple(variants),
    )
    return raw, sessions, series


def fetch_unverified(symbols, start, end, availability_delay_seconds,
                     dataset_root, secret_path, sender, clock, modules):
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials,
    )
    request = modules["alpaca_adapter"].build_historical_request(
        symbols, start, end,
    )
    pages = modules["alpaca_fetch"].fetch_all(
        request, credentials, sender, clock, modules["alpaca_adapter"],
    )
    parsed_pages = tuple(page.parsed_page for page in pages)
    model = modules["alpaca_dataset"].AvailabilityModel(
        "qie.bar-end-delay.v1", availability_delay_seconds,
        "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", False, None,
    )
    created_at = clock()
    dataset = modules["alpaca_dataset"].build_dataset(
        parsed_pages, model, (), created_at,
    )
    stored = modules["dataset_store"].persist_bundle(
        dataset_root, dataset, pages, modules["alpaca_dataset"],
    )
    return {
        "status": "RESEARCH_DATASET_ONLY",
        "dataset_id": dataset.dataset_id,
        "symbols": list(dataset.symbols),
        "bar_count": len(dataset.bars),
        "certification_eligible": False,
        "availability_empirically_verified": False,
        "dataset_manifest_hash": dataset.manifest_hash,
        "bundle_manifest_hash": stored["manifest_hash"],
        "directory": stored["directory"],
    }


def fetch_certification_dataset(symbols, start, end, evidence, dataset_root,
                                secret_path, sender, clock, modules):
    modules["availability_probe"].validate_evidence(evidence)
    if evidence.status != "EMPIRICALLY_VERIFIED":
        raise ValueError("availability evidence is not empirically verified")
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials,
    )
    request = modules["alpaca_adapter"].build_historical_request(symbols, start, end)
    pages = modules["alpaca_fetch"].fetch_all(
        request, credentials, sender, clock, modules["alpaca_adapter"],
    )
    dataset = modules["alpaca_dataset"].build_dataset(
        tuple(page.parsed_page for page in pages),
        modules["availability_probe"].to_dataset_model(
            evidence, modules["alpaca_dataset"],
        ), (), clock(),
    )
    stored = modules["dataset_store"].persist_bundle(
        dataset_root, dataset, pages, modules["alpaca_dataset"],
    )
    return dataset, stored


def main(argv=None):
    parser = argparse.ArgumentParser(description="QIE local research data operator")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch-historical-unverified")
    fetch.add_argument("--symbol", action="append", required=True)
    fetch.add_argument("--start", required=True)
    fetch.add_argument("--end", required=True)
    fetch.add_argument("--availability-delay-seconds", type=int, default=5)
    fetch.add_argument("--dataset-root")
    fetch.add_argument("--secret-path")
    certified = commands.add_parser("fetch-historical-certified")
    certified.add_argument("--symbol", action="append", required=True)
    certified.add_argument("--start", required=True)
    certified.add_argument("--end", required=True)
    certified.add_argument("--availability-evidence", required=True)
    certified.add_argument("--dataset-root")
    certified.add_argument("--secret-path")
    ecb = commands.add_parser("fetch-ecb-fx")
    ecb.add_argument("--evidence-root")
    calendar = commands.add_parser("fetch-calendar")
    calendar.add_argument("--start", required=True)
    calendar.add_argument("--end", required=True)
    calendar.add_argument("--evidence-root")
    calendar.add_argument("--secret-path")
    observe = commands.add_parser("availability-observe")
    observe.add_argument("--symbol", required=True)
    observe.add_argument("--event-start", required=True)
    observe.add_argument("--secret-path")
    observe.add_argument("--evidence-root")
    availability_status = commands.add_parser("availability-status")
    availability_status.add_argument("--evidence-root")
    availability_status.add_argument("--finalize", action="store_true")
    quant = commands.add_parser("quant-evaluate-batch")
    quant.add_argument("--input", required=True)
    quant.add_argument("--evidence-root")
    parser.add_argument("--runtime-root")
    args = parser.parse_args(argv)
    modules = {
        name: _load("qie-research", name) for name in (
            "alpaca_adapter", "alpaca_fetch", "alpaca_dataset", "dataset_store",
            "availability_probe", "availability_collector", "availability_store",
            "artifact_io", "ecb_fx", "alpaca_calendar", "market_clock",
            "bootstrap", "certification", "validation", "experiment_registry",
            "quant_metrics", "quant_orchestrator", "code_provenance", "policy",
        )
    }
    modules.update({
        name: _load("qie-paper", name) for name in (
            "config", "secret_store", "alpaca_client", "readiness_registry",
        )
    })
    now_fn = lambda: datetime.datetime.now(datetime.timezone.utc)
    runtime_root = args.runtime_root or default_runtime_root()
    evidence_root = getattr(args, "evidence_root", None) or default_evidence_root()
    secret_path = getattr(args, "secret_path", None) or modules["secret_store"].default_path()
    if args.command == "fetch-ecb-fx":
        snapshot = modules["ecb_fx"].fetch(
            modules["ecb_fx"].urllib_sender, now_fn,
        )
        selected = modules["ecb_fx"].rate_at(snapshot, now_fn())
        artifact = modules["artifact_io"].persist(evidence_root, "fx", snapshot)
        connection = _readiness_connection(modules, runtime_root)
        try:
            modules["readiness_registry"].record(
                connection, "FX", "VERIFIED", artifact["content_hash"],
                artifact["path"], now_fn(),
                {"provider": "ECB", "event_at": selected.event_at.isoformat()},
            )
        finally:
            connection.close()
        result = {"status": "VERIFIED", "provider": "ECB",
                  "rate": selected.quote_per_base, **artifact}
    elif args.command == "fetch-calendar":
        credentials = modules["secret_store"].load(
            secret_path, modules["config"].Credentials,
        )
        response = modules["alpaca_client"].execute(
            modules["config"].research_network_config(True), credentials,
            modules["alpaca_client"].calendar_request(args.start, args.end),
            modules["alpaca_client"].urllib_sender,
        )
        snapshot = modules["alpaca_calendar"].parse_snapshot(
            response.payload, response.response_hash, now_fn(), modules["market_clock"],
        )
        artifact = modules["artifact_io"].persist(evidence_root, "calendar", snapshot)
        connection = _readiness_connection(modules, runtime_root)
        try:
            modules["readiness_registry"].record(
                connection, "CALENDAR", "VERIFIED", artifact["content_hash"],
                artifact["path"], now_fn(), {"sessions": len(snapshot.sessions)},
            )
        finally:
            connection.close()
        result = {"status": "VERIFIED", "sessions": len(snapshot.sessions), **artifact}
    elif args.command == "availability-observe":
        credentials = modules["secret_store"].load(
            secret_path, modules["config"].Credentials,
        )
        item = modules["availability_collector"].observe(
            args.symbol.strip().upper(), _timestamp(args.event_start), credentials,
            modules["alpaca_fetch"].urllib_sender, now_fn, time.sleep,
            modules["alpaca_adapter"], modules["alpaca_fetch"],
            modules["availability_probe"],
        )
        os.makedirs(evidence_root, exist_ok=True)
        connection = modules["availability_store"].connect(
            os.path.join(evidence_root, "availability-observations.sqlite3"),
        )
        try:
            modules["availability_store"].add(
                connection, item, modules["availability_probe"],
            )
        finally:
            connection.close()
        result = {"status": "OBSERVATION_RECORDED", "symbol": item.symbol,
                  "event_start": item.event_start.isoformat()}
    elif args.command == "availability-status":
        os.makedirs(evidence_root, exist_ok=True)
        connection = modules["availability_store"].connect(
            os.path.join(evidence_root, "availability-observations.sqlite3"),
        )
        try:
            observations = modules["availability_store"].all_observations(
                connection, modules["availability_probe"],
            )
        finally:
            connection.close()
        if not observations:
            result = {"status": "NO_OBSERVATIONS", "observation_count": 0}
        else:
            evidence = modules["availability_probe"].build_evidence(observations)
            result = {"status": evidence.status,
                      "observation_count": evidence.observation_count,
                      "session_count": evidence.session_count,
                      "model_delay_seconds": evidence.model_delay_seconds}
            if args.finalize:
                try:
                    path = modules["availability_probe"].persist(evidence_root, evidence)
                except modules["availability_probe"].AvailabilityProbeError:
                    path = os.path.join(
                        evidence_root, "availability-" + evidence.evidence_hash + ".json",
                    )
                    if not os.path.isfile(path):
                        raise
                    modules["availability_probe"].load(path)
                with open(path, "rb") as source:
                    content_hash = hashlib.sha256(source.read()).hexdigest()
                artifact = {"path": path, "content_hash": content_hash}
                result.update(artifact)
                ready = _readiness_connection(modules, runtime_root)
                try:
                    modules["readiness_registry"].record(
                        ready, "AVAILABILITY", evidence.status,
                        artifact["content_hash"], artifact["path"], now_fn(),
                        {"observations": evidence.observation_count,
                         "sessions": evidence.session_count},
                    )
                finally:
                    ready.close()
    elif args.command == "fetch-historical-certified":
        evidence = modules["availability_probe"].load(args.availability_evidence)
        dataset, stored = fetch_certification_dataset(
            tuple(args.symbol), _timestamp(args.start), _timestamp(args.end),
            evidence, args.dataset_root or default_dataset_root(), secret_path,
            modules["alpaca_fetch"].urllib_sender, now_fn, modules,
        )
        manifest_path = os.path.join(stored["directory"], "manifest.json")
        connection = _readiness_connection(modules, runtime_root)
        try:
            modules["readiness_registry"].record(
                connection, "DATASET", "CERTIFICATION_ELIGIBLE",
                stored["manifest_hash"], manifest_path, now_fn(),
                {"dataset_id": dataset.dataset_id, "bars": len(dataset.bars)},
            )
        finally:
            connection.close()
        result = {"status": "CERTIFICATION_ELIGIBLE",
                  "dataset_id": dataset.dataset_id, "bar_count": len(dataset.bars),
                  "directory": stored["directory"],
                  "manifest_hash": stored["manifest_hash"]}
    elif args.command == "quant-evaluate-batch":
        try:
            with open(args.input, encoding="utf-8") as source:
                batch = json.load(source)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("quant batch input is unreadable") from exc
        if not isinstance(batch, dict) or set(batch) != {"experiments"}:
            raise ValueError("quant batch JSON shape is invalid")
        expected_strategies = {
            "ORB_LONG_V1", "VWAP_PULLBACK_LONG_V1", "MEAN_REVERSION_LONG_V1",
        }
        observed_strategies = [
            item.get("strategy_id") for item in batch["experiments"]
            if isinstance(item, dict)
        ]
        if (len(observed_strategies) != 3
                or set(observed_strategies) != expected_strategies):
            raise ValueError("quant batch must contain each MVP strategy exactly once")
        readiness = _readiness_connection(modules, runtime_root)
        try:
            current = modules["readiness_registry"].latest(readiness, now_fn())
            dataset_item = current.get("DATASET")
            if (not dataset_item or not dataset_item["valid"]
                    or dataset_item["status"] != "CERTIFICATION_ELIGIBLE"):
                raise ValueError("no certification-eligible dataset is registered")
            data_hash = dataset_item["artifact_hash"]
            code_snapshot = modules["code_provenance"].snapshot(ROOT)
            code_artifact = modules["artifact_io"].persist(
                evidence_root, "code", code_snapshot,
            )
            config_artifact = modules["artifact_io"].persist(evidence_root, "quant-config", {
                "policy": modules["policy"].DEFAULT_POLICY,
                "walk_forward": modules["validation"].DEFAULT_SPEC,
                "bootstrap": modules["bootstrap"].DEFAULT_SPEC,
                "certification": modules["certification"].DEFAULT_SPEC,
            })
            os.makedirs(runtime_root, exist_ok=True)
            experiments = modules["experiment_registry"].connect(
                os.path.join(runtime_root, "experiments.sqlite3"),
            )
            reports = []
            try:
                for raw_experiment in batch["experiments"]:
                    raw, sessions, series = _evaluation_series(raw_experiment, modules)
                    spec = modules["quant_orchestrator"].QuantRunSpec(
                        str(raw["experiment_id"]), str(raw["strategy_id"]),
                        str(raw["strategy_version"]), raw["hypothesis_index"],
                        sessions, data_hash, code_snapshot.code_hash,
                        config_artifact["content_hash"],
                    )
                    run = modules["quant_orchestrator"].run(
                        spec, series, experiments, now_fn(), modules,
                    )
                    reports.append({
                        "experiment_id": spec.experiment_id,
                        "strategy_id": spec.strategy_id,
                        "outcome": run.decision.outcome.value,
                        "reasons": [reason.value for reason in run.decision.reasons],
                        "holdout_evaluated": run.holdout_evaluated,
                        "metrics_hash": run.final_metrics_hash,
                    })
            finally:
                experiments.close()
            if not reports:
                raise ValueError("quant batch contains no experiments")
            outcomes = {item["outcome"] for item in reports}
            overall = ("PASS" if "QUANT_GATE_PASS" in outcomes else
                       "INSUFFICIENT_EVIDENCE" if "INSUFFICIENT_EVIDENCE" in outcomes
                       else "REJECT")
            report_artifact = modules["artifact_io"].persist(evidence_root, "quant-report", {
                "overall": overall, "dataset_hash": data_hash,
                "code_hash": code_snapshot.code_hash,
                "code_artifact_hash": code_artifact["content_hash"],
                "config_hash": config_artifact["content_hash"],
                "experiments": reports,
            })
            modules["readiness_registry"].record(
                readiness, "QUANT_GATE", overall,
                report_artifact["content_hash"], report_artifact["path"],
                now_fn(), {"experiments": len(reports)},
            )
            result = {"status": overall, "experiments": reports,
                      "report": report_artifact["path"]}
        finally:
            readiness.close()
    else:
        result = fetch_unverified(
            tuple(args.symbol), _timestamp(args.start), _timestamp(args.end),
            args.availability_delay_seconds,
            args.dataset_root or default_dataset_root(), secret_path,
            modules["alpaca_fetch"].urllib_sender, now_fn, modules,
        )
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
