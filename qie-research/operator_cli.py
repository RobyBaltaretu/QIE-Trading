#!/usr/bin/env python3
"""Local QIE research data operator; never certifies unverified data."""

import argparse
import concurrent.futures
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


def _calendar(path, modules):
    calendar, calendar_hash = modules["artifact_io"].load(path)
    if calendar["schema_version"] != modules["market_clock"].CALENDAR_SCHEMA:
        raise ValueError("pipeline requires a market-calendar artifact")
    clock = modules["market_clock"]
    records = tuple(clock.SessionRecord(**{**row, "open_at": _timestamp(row["open_at"]),
                    "close_at": _timestamp(row["close_at"])}) for row in calendar["sessions"])
    clock.validate_calendar(clock.CalendarSnapshot(**{
        **calendar, "generated_at": _timestamp(calendar["generated_at"]), "sessions": records}))
    sessions_by_date = {row.session_date: (row.open_at, row.close_at) for row in records}
    return sessions_by_date, calendar_hash


def _regenerate(args, modules):
    code = modules["code_provenance"].snapshot(ROOT)
    bundle = modules["dataset_store"].verify_bundle(args.dataset_dir)
    dataset = modules["dataset_store"].load_bundle(
        args.dataset_dir, modules["alpaca_adapter"], modules["alpaca_dataset"],
    )
    try:
        sessions_by_date, calendar_hash = _calendar(args.calendar_evidence, modules)
        if not set(dataset.symbols) <= set(modules["quote_store"].SYMBOLS):
            raise ValueError("dataset outside current research universe")
        raw_universe, universe_hash = modules["artifact_io"].load(args.universe_evidence)
        raw_fx, fx_hash = modules["artifact_io"].load(args.fx_evidence)
        ecb = modules["ecb_fx"]
        rates = tuple(ecb.FxRate(**{**row, "event_at": _timestamp(row["event_at"]),
                                    "available_at": _timestamp(row["available_at"])})
                      for row in raw_fx["rates"])
        if (raw_fx["source_url"] != ecb.ECB_HISTORY_URL
                or len({r.event_at for r in rates}) != len(rates)
                or any(r.available_at < r.event_at + datetime.timedelta(days=1) for r in rates)):
            raise ValueError("invalid ECB history")
        fx = ecb.FxSnapshot(raw_fx["source_url"], _timestamp(raw_fx["retrieved_at"]),
                            raw_fx["response_hash"], rates)
        daily = modules["daily_universe"].build(
            raw_universe, fx, dataset, sessions_by_date, args.benchmark.strip().upper(),
            args.evidence_root or default_evidence_root(), modules, _timestamp,
            args.runtime_root or default_runtime_root())
        with open(args.catalyst_evidence, encoding="utf-8") as source:
            raw_catalysts = json.load(source)
        catalyst_evidence = tuple(
            modules["replay_pipeline"].CatalystEvidence(
                item["symbol"], item["session_date"], item["state"],
                _timestamp(item["available_at"]),
                item["source_hash"],
            ) for item in raw_catalysts
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, KeyError) as exc:
        raise ValueError("pipeline evidence files are invalid") from exc
    pipeline_result = modules["replay_pipeline"].generate(
        dataset, (), catalyst_evidence,
        args.benchmark.strip().upper(), modules, sessions_by_date, daily=daily,
    )
    first = min(bar.event_start.date().isoformat() for bar in dataset.bars)
    last = max(bar.event_start.date().isoformat() for bar in dataset.bars)
    sessions = sorted(day for day in sessions_by_date if first <= day <= last)
    experiments = []
    for index, series in enumerate(pipeline_result.base_series, 1):
        def rows(items):
            return [{"session_id": item.session_id,
                     "available_at": item.available_at.isoformat(),
                     "net_r": item.net_r, "realized_cost_r": item.realized_cost_r,
                     "evidence_hash": item.evidence_hash} for item in items]
        experiments.append({
            "experiment_id": "%s-%s" % (
                dataset.dataset_id, series.strategy_id.lower().replace("_", "-")),
            "strategy_id": series.strategy_id, "strategy_version": "1.0.0",
            "hypothesis_index": index, "sessions": sessions,
            "regime": series.regime, "outcomes": rows(series.outcomes),
            "neighboring_variants": [{
                "variant_id": item.variant_id,
                "config_hash": item.config_hash,
                "outcomes": rows(item.outcomes),
            } for item in series.neighboring_variants],
        })
    if code != modules["code_provenance"].snapshot(ROOT):
        raise ValueError("source changed during replay")
    document = {
        "schema": "qie.quant-batch.v2", "experiments": experiments,
        "dataset_hash": bundle["manifest_hash"], "calendar_hash": calendar_hash,
        "generator_code_hash": code.code_hash, "pipeline_hash": pipeline_result.run_hash,
        "executions": pipeline_result.executions,
        "execution_metrics": pipeline_result.execution_metrics,
        "no_trade_counts": pipeline_result.no_trade_counts,
        "skipped_session_groups": pipeline_result.skipped_session_groups,
        "benchmark": args.benchmark.strip().upper(),
        "universe_hash": universe_hash, "fx_hash": fx_hash, "certification_eligible": False,
        "daily_selection": {day: dict(snapshot_hash=s.snapshot_hash, symbols=list(s.symbols),
                                     exclusions=s.exclusions, fx_hash=s.fx_source_hash,
                                     ceiling_usd=s.ceiling_usd) for day, s in daily.items()},
        "catalysts": raw_catalysts,
    }
    return document, pipeline_result.base_series, code


def _verified_replay(args, modules, batch_hash):
    document, series, code = _regenerate(args, modules)
    if modules["artifact_io"].digest(document) != batch_hash:
        raise ValueError("batch differs from recomputed dataset, code or outcomes")
    return document, series, code


def fetch_unverified(symbols, start, end, availability_delay_seconds,
                     dataset_root, secret_path, sender, clock, modules, *, minute_feed=None):
    adapter = modules["alpaca_adapter"]
    if minute_feed is not None:
        if availability_delay_seconds is not None:
            raise ValueError("minute availability is the capture timestamp")
        request = adapter.minute_history(symbols, start, end, minute_feed, clock())
        availability_delay_seconds = 0
    else:
        request = adapter.build_historical_request(symbols, start, end)
        if availability_delay_seconds is None:
            availability_delay_seconds = 5
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials,
    )
    pages = modules["alpaca_fetch"].fetch_all(
        request, credentials, sender, clock, modules["alpaca_adapter"],
    )
    parsed_pages = tuple(page.parsed_page for page in pages)
    availability = modules["alpaca_dataset"].AvailabilityModel
    if minute_feed is not None:
        model = availability("qie.capture-time.v1", 0, "PAGE_RETRIEVED_AT", False, None)
    else:
        model = availability("qie.bar-end-delay.v1", availability_delay_seconds,
                             "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", False, None)
    created_at = clock()
    dataset = modules["alpaca_dataset"].build_dataset(
        parsed_pages, model, (), created_at,
    )
    stored = modules["dataset_store"].persist_bundle(
        dataset_root, dataset, pages, modules["alpaca_dataset"],
    )
    return {
        "status": "RESEARCH_DATASET_ONLY",
        "feed": request.feed, "timeframe": request.timeframe,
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
    for symbol in symbols:
        observations = tuple(item for item in evidence.observations
                             if item.symbol == symbol)
        if (not observations or modules["availability_probe"].build_evidence(
                observations).status != "EMPIRICALLY_VERIFIED"):
            raise ValueError("availability evidence is insufficient for %s" % symbol)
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
    listings = commands.add_parser("freeze-listings")
    listings.add_argument("--evidence-root")
    listings.add_argument("--secret-path")
    actions = commands.add_parser("fetch-corporate-actions")
    actions.add_argument("--symbol", action="append", required=True)
    actions.add_argument("--start", type=datetime.date.fromisoformat, required=True)
    actions.add_argument("--end", type=datetime.date.fromisoformat, required=True)
    actions.add_argument("--evidence-root")
    actions.add_argument("--secret-path")
    fetch = commands.add_parser("fetch-historical-unverified")
    fetch.add_argument("--symbol", action="append", required=True)
    fetch.add_argument("--start", required=True)
    fetch.add_argument("--end", required=True)
    fetch.add_argument("--availability-delay-seconds", type=int)
    fetch.add_argument("--minute-feed", choices=("iex", "sip"))
    fetch.add_argument("--dataset-root")
    fetch.add_argument("--secret-path")
    certified = commands.add_parser("fetch-historical-certified")
    certified.add_argument("--symbol", action="append", required=True)
    certified.add_argument("--start", required=True)
    certified.add_argument("--end", required=True)
    certified.add_argument("--availability-evidence", required=True)
    certified.add_argument("--dataset-root")
    certified.add_argument("--secret-path")
    spreads = commands.add_parser("daily-spreads")
    spreads.add_argument("--calendar-evidence", required=True)
    spreads.add_argument("--session", required=True)
    spreads.add_argument("--evidence-root")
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
    watch = commands.add_parser(
        "availability-watch",
        help="collect bounded first-availability observations during a live session",
    )
    watch.add_argument("--symbol", action="append", required=True)
    watch.add_argument("--bars", type=int, default=1)
    watch.add_argument("--secret-path")
    watch.add_argument("--evidence-root")
    availability_status = commands.add_parser("availability-status")
    availability_status.add_argument("--evidence-root")
    availability_status.add_argument("--finalize", action="store_true")
    quant = commands.add_parser("quant-evaluate-batch")
    quant.add_argument("--input", required=True)
    quant.add_argument("--evidence-root")
    pipeline = commands.add_parser("pipeline-generate-batch")
    for command in (pipeline, quant):
        command.add_argument("--dataset-dir", required=True)
        command.add_argument("--universe-evidence", required=True)
        command.add_argument("--fx-evidence", required=True)
        command.add_argument("--catalyst-evidence", required=True)
        command.add_argument("--benchmark", default="SPY")
        command.add_argument("--calendar-evidence", required=True)
    pipeline.add_argument("--evidence-root")
    parser.add_argument("--runtime-root")
    args = parser.parse_args(argv)
    modules = {
        name: _load("qie-research", name) for name in (
            "alpaca_adapter", "alpaca_fetch", "alpaca_dataset", "dataset_store",
            "availability_probe", "availability_collector", "availability_store",
            "artifact_io", "ecb_fx", "alpaca_calendar", "market_clock", "corporate_actions",
            "bootstrap", "certification", "validation", "experiment_registry",
            "quant_metrics", "quant_orchestrator", "code_provenance", "policy",
            "replay_pipeline", "features", "point_in_time", "regime",
            "strategies", "backtest", "listing_history", "daily_universe", "universe", "daily_spreads",
        )
    }
    modules.update({
        name: _load("qie-paper", name) for name in (
            "config", "secret_store", "alpaca_client", "readiness_registry", "quote_store", "quote_observation",
        )
    })
    now_fn = lambda: datetime.datetime.now(datetime.timezone.utc)
    runtime_root = args.runtime_root or default_runtime_root()
    evidence_root = getattr(args, "evidence_root", None) or default_evidence_root()
    secret_path = getattr(args, "secret_path", None) or modules["secret_store"].default_path()
    if args.command == "daily-spreads":
        sessions, digest = _calendar(args.calendar_evidence, modules)
        day = args.session
        if day not in sessions or sessions[day][1] > now_fn():
            raise ValueError("completed calendar session required")
        rows = modules["daily_spreads"].rebuild(
            runtime_root, {day: sessions[day]}, modules, _timestamp)[day]
        report = dict(schema="qie.daily-spreads.v1", session=day, calendar_hash=digest,
                      feed="iex", certification_eligible=False, symbols=rows)
        artifacts = modules["artifact_io"]
        saved = artifacts.persist(evidence_root, "daily-spreads", report)
        if artifacts.load(saved["path"]) != (report, saved["content_hash"]):
            raise ValueError("daily spread evidence readback mismatch")
        result = dict(status="RESEARCH_ONLY", **saved, **report)
    elif args.command == "fetch-ecb-fx":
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
                expires_at=selected.event_at + modules["ecb_fx"].MAX_AGE,
            )
        finally:
            connection.close()
        result = {"status": "VERIFIED", "provider": "ECB",
                  "rate": selected.quote_per_base, **artifact}
    elif args.command == "freeze-listings":
        result = modules["listing_history"].collect(evidence_root, secret_path, modules, now_fn)
    elif args.command == "fetch-corporate-actions":
        channel = modules["corporate_actions"]
        symbols = tuple(s.strip().upper() for s in args.symbol)
        channel.query(symbols, args.start, args.end)
        credentials = modules["secret_store"].load(secret_path, modules["config"].Credentials)

        def get_actions(url):
            return modules["alpaca_fetch"].urllib_sender(
                "GET", url, credentials.headers(), None, 15)

        saved = channel.capture(evidence_root, symbols, args.start, args.end, get_actions,
                                now_fn, modules["artifact_io"])
        result = {"status": "RESEARCH_ONLY", "certification_eligible": False, **saved}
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
    elif args.command == "availability-watch":
        if args.bars < 1 or args.bars > 1000:
            raise ValueError("--bars must be between 1 and 1000")
        symbols = tuple(dict.fromkeys(symbol.strip().upper() for symbol in args.symbol))
        if (not symbols or len(symbols) > 25
                or any(not symbol or not symbol.replace(".", "").isalnum()
                       for symbol in symbols)):
            raise ValueError("--symbol values are invalid or exceed 25 symbols")
        credentials = modules["secret_store"].load(
            secret_path, modules["config"].Credentials,
        )
        os.makedirs(evidence_root, exist_ok=True)
        store_path = os.path.join(evidence_root, "availability-observations.sqlite3")
        connection = modules["availability_store"].connect(store_path)
        recorded = []
        try:
            for _ in range(args.bars):
                event_start = modules["availability_collector"].next_five_minute_event_start(
                    now_fn(),
                )
                now = now_fn()
                if event_start > now:
                    time.sleep((event_start - now).total_seconds())
                def collect(symbol):
                    return modules["availability_collector"].observe(
                        symbol, event_start, credentials,
                        modules["alpaca_fetch"].urllib_sender, now_fn, time.sleep,
                        modules["alpaca_adapter"], modules["alpaca_fetch"],
                        modules["availability_probe"],
                    )
                # All symbols share the same bar boundary, so polling them in
                # parallel reduces wall-clock time without weakening evidence.
                with concurrent.futures.ThreadPoolExecutor(
                        max_workers=len(symbols), thread_name_prefix="qie-availability") as pool:
                    items = list(pool.map(collect, symbols))
                for item in items:
                    modules["availability_store"].add(
                        connection, item, modules["availability_probe"],
                    )
                    recorded.append(item.event_start.isoformat() + ":" + item.symbol)
        finally:
            connection.close()
        result = {"status": "OBSERVATIONS_RECORDED", "symbols": list(symbols),
                  "observation_count": len(recorded), "event_starts": recorded,
                  "store_path": store_path}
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
    elif args.command == "pipeline-generate-batch":
        document, _, _ = _regenerate(args, modules)
        artifact = modules["artifact_io"].persist(evidence_root, "quant-batch", document)
        result = {"status": "BATCH_GENERATED_NOT_CERTIFIED",
                  "pipeline_hash": document["pipeline_hash"],
                  "experiments": len(document["experiments"]), **artifact}
    elif args.command == "quant-evaluate-batch":
        try:
            batch, batch_hash = modules["artifact_io"].load(args.input)
        except modules["artifact_io"].ArtifactError as exc:
            raise ValueError("quant batch input is unreadable") from exc
        if (not isinstance(batch, dict) or batch.get("schema") != "qie.quant-batch.v2"
                or not isinstance(batch.get("experiments"), list)):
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
            calendar_item = current.get("CALENDAR")
            if (data_hash != batch.get("dataset_hash") or not calendar_item
                    or not calendar_item["valid"] or calendar_item["status"] != "VERIFIED"
                    or calendar_item["artifact_hash"] != batch.get("calendar_hash")):
                raise ValueError("batch does not match the registered dataset and calendar")
            batch, generated, code_snapshot = _verified_replay(args, modules, batch_hash)
            if data_hash != batch["dataset_hash"] or calendar_item["artifact_hash"] != batch["calendar_hash"]:
                raise ValueError("recomputed inputs differ from registry")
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
                for raw, series in zip(batch["experiments"], generated, strict=True):
                    sessions = tuple(datetime.date.fromisoformat(day) for day in raw["sessions"])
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
                        "aggregate": run.aggregate,
                    })
            finally:
                experiments.close()
            if not reports:
                raise ValueError("quant batch contains no experiments")
            outcomes = {item["outcome"] for item in reports}
            if "QUANT_GATE_PASS" in outcomes:
                raise ValueError("development batch cannot certify a strategy")
            overall = ("INSUFFICIENT_EVIDENCE" if "INSUFFICIENT_EVIDENCE" in outcomes
                       else "REJECT")
            report_artifact = modules["artifact_io"].persist(evidence_root, "quant-report", {
                "overall": overall, "dataset_hash": data_hash, "batch_hash": batch_hash,
                "calendar_hash": batch["calendar_hash"],
                "code_hash": code_snapshot.code_hash, "generator_code_hash": batch["generator_code_hash"],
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
            modules["alpaca_fetch"].urllib_sender, now_fn, modules, minute_feed=args.minute_feed,
        )
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
