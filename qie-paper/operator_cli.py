#!/usr/bin/env python3
"""Safe local operator commands for QIE paper infrastructure."""

import argparse
import datetime
import getpass
import importlib.util
import json
import os
import sys
import threading


HERE = os.path.dirname(os.path.abspath(__file__))
# ADR-009 is conditional. Keep readiness closed until the quantitative and
# operational gates and the per-order owner permit are enforced end to end.
PAPER_POLICY_APPROVED = False


def _load(name, directory=HERE):
    spec = importlib.util.spec_from_file_location("qie_operator_" + name,
                                                  os.path.join(directory, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _modules():
    names = ("config", "secret_store", "operator_access", "paper_private",
             "runtime", "oms", "reservations", "owner_permit_secret",
             "risk_ledger", "observability", "performance", "dashboard",
             "dashboard_reads", "paper_observation", "chart_history",
             "quote_observation", "quote_store",
             "research_supervisor",
             "alpaca_client", "snapshots", "read_only_validation",
             "readiness_registry", "execution", "bracket_reconciliation",
             "recovery", "settlement", "process_lock", "gap_recovery", "stream_service", "stream_runtime",
             "stream_health", "stream_supervisor", "alpaca_stream", "trade_updates",
             "paper_orchestrator", "recommendation", "broker_preflight", "preflight")
    modules = {name: _load(name) for name in names}
    research = os.path.join(os.path.dirname(HERE), "qie-research")
    modules.update({name: _load(name, research) for name in (
        "alpaca_minute", "alpaca_fetch", "artifact_io", "sizing", "policy", "ecb_fx",
        "availability_collector", "availability_probe", "availability_store",
        "alpaca_adapter", "market_clock", "alpaca_calendar", "listing_history",
    )})
    modules["risk_gateway"] = _load(
        "gateway", os.path.join(os.path.dirname(HERE), "trader-risk"))
    return modules


def _observe_stream(args, runtime_root, secret_path, modules, now_fn):
    credentials = modules["secret_store"].load(secret_path, modules["config"].Credentials)
    os.makedirs(runtime_root, exist_ok=True)
    lock = modules["process_lock"].ProcessLock(os.path.join(runtime_root, "qie-stream.lock"))
    with lock:
        readiness = modules["readiness_registry"].connect(
            os.path.join(runtime_root, "readiness.sqlite3"),
        )
        try:
            now = now_fn()
            calendar = modules["readiness_registry"].latest(readiness, now).get("CALENDAR")
            if not calendar or not calendar["valid"] or calendar["status"] != "VERIFIED":
                raise ValueError("stream observation requires a verified calendar")
            payload, digest = modules["artifact_io"].load(calendar["artifact_path"])
            if digest != calendar["artifact_hash"]:
                raise ValueError("calendar artifact does not match readiness")
            sessions = []
            for row in payload["sessions"]:
                start = datetime.datetime.fromisoformat(row["open_at"])
                end = datetime.datetime.fromisoformat(row["close_at"])
                if start <= now < end:
                    sessions.append((start, end))
            if len(sessions) != 1:
                raise ValueError("stream observation requires one open regular session")
            start, end = sessions[0]
            result = modules["stream_service"].run(
                credentials, args.symbol, runtime_root, args.duration_seconds,
                modules, start, end, now_fn=now_fn,
            )
            artifact = modules["artifact_io"].persist(
                args.evidence_root or os.path.join(os.path.dirname(runtime_root), "evidence"),
                "stream-observation", {"symbols": args.symbol, "calendar_hash": digest,
                                       "status_at_shutdown": result.status, "health": result},
            )
        finally:
            readiness.close()
    return {"observation_status": result.status, "service_stopped": True,
            "open_gaps": len(result.open_gaps), "health_head": result.head_hash, **artifact}


def _credentials_ready(secret_path, modules):
    try:
        modules["secret_store"].load(secret_path, modules["config"].Credentials)
    except Exception:
        return False
    return True


def _read_verified_artifact(kind, expected_status, readiness, modules):
    item = readiness.get(kind)
    if not item or not item["valid"] or item["status"] != expected_status:
        raise ValueError("dry-run requires verified %s evidence" % kind)
    document, digest = modules["artifact_io"].load(item["artifact_path"])
    if digest != item["artifact_hash"]:
        raise ValueError("dry-run evidence hash changed for %s" % kind)
    return document, digest


def _run_paper_dry(args, runtime_item, secret_path, now, modules):
    import sqlite3

    credentials = modules["secret_store"].load(secret_path, modules["config"].Credentials)
    ledger = modules["risk_ledger"].state(runtime_item.risk, now)
    if not ledger.execution_allowed or modules["oms"].list_states(runtime_item.oms):
        raise ValueError("first-order dry-run requires an empty OMS and an unblocked risk ledger")
    connection = modules["readiness_registry"].connect(
        os.path.join(runtime_item.root, "readiness.sqlite3"),
    )
    try:
        readiness = modules["readiness_registry"].latest(connection, now)
    finally:
        connection.close()
    fx, unused_hash = _read_verified_artifact("FX", "VERIFIED", readiness, modules)
    calendar, calendar_hash = _read_verified_artifact("CALENDAR", "VERIFIED", readiness, modules)
    quant, unused_hash = _read_verified_artifact("QUANT_GATE", "PASS", readiness, modules)
    with open(args.proposal, encoding="utf-8") as source:
        request = json.load(source)
    for field in ("decision_at", "expires_at"):
        request[field] = datetime.datetime.fromisoformat(request[field])
    proposal = modules["paper_orchestrator"].Proposal(**request)
    dataset = readiness.get("DATASET")
    if (not dataset or not dataset["valid"] or dataset["status"] != "CERTIFICATION_ELIGIBLE"
            or quant["dataset_hash"] != dataset["artifact_hash"]
            or quant.get("calendar_hash") != calendar_hash
            or not any(row["strategy_id"] == proposal.strategy_id
                       and row["outcome"] == "QUANT_GATE_PASS"
                       and row["metrics_hash"] == proposal.certification_hash
                       for row in quant["experiments"])):
        raise ValueError("proposal does not match the registered quantitative certification")
    stream_path = os.path.join(runtime_item.root, "stream-health.sqlite3")
    if not os.path.isfile(stream_path):
        raise ValueError("dry-run requires an active stream observation")
    connection = modules["stream_health"].connect(stream_path)
    try:
        stream = modules["stream_health"].health(connection, now, 90, (proposal.symbol,))
    finally:
        connection.close()
    if stream.status != "HEALTHY":
        raise ValueError("dry-run requires a healthy stream for the proposal symbol")
    quote_state = modules["quote_observation"].snapshot(
        os.path.join(runtime_item.root, "quote-observation.json"), now)
    quotes = [item for item in quote_state["items"]
              if item.get("symbol") == proposal.symbol and item.get("status") == "OBSERVED"]
    if quote_state["feed"] != "iex" or len(quotes) != 1:
        raise ValueError("dry-run requires a current IEX quote for the proposal symbol")
    quote = quotes[0]
    gateway = modules["risk_gateway"]
    session_open = any(
        datetime.datetime.fromisoformat(row["open_at"]) <= now <
        datetime.datetime.fromisoformat(row["close_at"])
        for row in calendar["sessions"])
    gateway_snapshot = gateway.RiskSnapshot(
        gateway.SCHEMA_VERSION, "paper-dry-" + proposal.recommendation_id,
        gateway.RESEARCH_ONLY, now, proposal.symbol, "LONG",
        float(proposal.entry_price), float(proposal.stop_price),
        float(proposal.target_price),
        gateway.QuoteSnapshot(
            proposal.symbol, float(quote["bid"]), float(quote["ask"]),
            datetime.datetime.fromisoformat(quote["timestamp"]),
            datetime.datetime.fromisoformat(quote_state["captured_at"]),
            "IEX", "UNKNOWN"),
        session_open, True, True, ledger.kill_switch)
    rows = []
    for row in fx["rates"]:
        rows.append(modules["ecb_fx"].FxRate(**{
            **row, "event_at": datetime.datetime.fromisoformat(row["event_at"]),
            "available_at": datetime.datetime.fromisoformat(row["available_at"]),
        }))
    selected_fx = modules["ecb_fx"].rate_at(modules["ecb_fx"].FxSnapshot(
        fx["source_url"], datetime.datetime.fromisoformat(fx["retrieved_at"]),
        fx["response_hash"], tuple(rows),
    ), proposal.decision_at)
    sizing = modules["sizing"]
    sizing_request = sizing.SizingRequest(
        sizing.SIZING_SCHEMA, proposal.recommendation_id, sizing.RESEARCH_ONLY,
        proposal.symbol, proposal.sector, "LONG", proposal.decision_at,
        proposal.entry_price, proposal.stop_price, 0, ledger.daily_loss_minor,
        ledger.weekly_loss_minor, ledger.drawdown_minor, 0, 0, 0, 0, False,
    )
    reservations = sqlite3.connect(":memory:", isolation_level=None)
    try:
        runtime_item.reservations.backup(reservations)
        prepared = modules["paper_orchestrator"].prepare(
            proposal, sizing_request, modules["policy"].DEFAULT_POLICY.risk,
            selected_fx, reservations, modules, now, gateway_snapshot,
        )
        result = modules["paper_orchestrator"].dry_run(
            prepared, credentials, modules["config"].research_network_config(True),
            modules["preflight"].DataHealth(
                "IEX", True, len(stream.open_gaps), stream.market_status, 90, calendar_hash,
            ), (), 0, ledger.kill_switch,
            "AUTORIZO PAPER QIE %s" % prepared.card.card_hash[:12], reservations,
            lambda at: modules["risk_ledger"].state(runtime_item.risk, at).execution_allowed,
            modules["alpaca_client"].urllib_sender, now, modules,
            clock=lambda: datetime.datetime.now(datetime.timezone.utc),
        )
    finally:
        reservations.close()
    report = {"scope": "PREVIEW_ONLY", "broker_get_calls": result.get_calls,
              "broker_post_calls": result.post_calls, "oms_state": result.oms_preview_state,
              "recommendation_hash": prepared.card.card_hash,
              "preflight_hash": result.preflight_report.report_hash,
              "payload_hash": result.preview.payload_hash}
    artifact = modules["artifact_io"].persist(
        args.evidence_root or os.path.join(os.path.dirname(runtime_item.root), "evidence"),
        "paper-dry-run", report,
    )
    return {**report, **artifact}


def _flags(secret_path, runtime_root, modules, now):
    readiness_path = os.path.join(runtime_root, "readiness.sqlite3")
    flags = {name: False for name in modules["runtime"].EXTERNAL_FLAGS}
    flags["credentials_ready"] = _credentials_ready(secret_path, modules)
    # Program approval is not an order-specific signed permit.
    flags["owner_authorized"] = False
    if os.path.isfile(readiness_path):
        connection = modules["runtime"].open_read_connection(readiness_path)
        try:
            flags = modules["readiness_registry"].external_flags(
                connection, flags["credentials_ready"], False, now,
            )
        finally:
            connection.close()
    stream_path = os.path.join(runtime_root, "stream-health.sqlite3")
    if os.path.isfile(stream_path):
        # stream_health.health opens its own consistent read transaction.
        stream = modules["runtime"].open_read_connection(stream_path, begin_snapshot=False)
        try:
            flags["stream_ready"] = modules["stream_health"].health(stream, now).status == "HEALTHY"
        except modules["stream_health"].StreamHealthError:
            flags["stream_ready"] = False
        finally:
            stream.close()
    return flags


def _dashboard_evidence(runtime_root, modules):
    """Publish verified readiness metadata without local paths or artifact contents."""
    path = os.path.join(runtime_root, "readiness.sqlite3")
    if not os.path.isfile(path):
        return {"source": "readiness_registry", "items": []}
    connection = modules["runtime"].open_read_connection(path)
    try:
        items = modules["readiness_registry"].latest(
            connection, datetime.datetime.now(datetime.timezone.utc),
        )
        return {"source": "readiness_registry", "items": [
            {"kind": kind, "status": item["status"], "valid": item["valid"],
             "observed_at": item["observed_at"], "expires_at": item["expires_at"],
             "artifact_hash": item["artifact_hash"]}
            for kind, item in sorted(items.items())
        ]}
    finally:
        connection.close()


def _quote_quality(runtime_root, modules, now):
    readiness_path = os.path.join(runtime_root, "readiness.sqlite3")
    readiness = modules["runtime"].open_read_connection(readiness_path)
    try:
        calendar = modules["readiness_registry"].latest(readiness, now).get("CALENDAR")
    finally:
        readiness.close()
    if not calendar or not calendar["valid"] or calendar["status"] != "VERIFIED":
        raise ValueError("quote analysis requires a verified calendar")
    payload, digest = modules["artifact_io"].load(calendar["artifact_path"])
    if (digest != calendar["artifact_hash"]
            or payload.get("schema_version") != modules["market_clock"].CALENDAR_SCHEMA):
        raise ValueError("quote analysis calendar integrity failed")
    sessions = tuple((datetime.datetime.fromisoformat(row["open_at"]),
                      datetime.datetime.fromisoformat(row["close_at"]))
                     for row in payload["sessions"])
    quote_path = os.path.join(runtime_root, "quote-observations.sqlite3")
    quotes = modules["runtime"].open_read_connection(quote_path, begin_snapshot=False)
    try:
        return modules["quote_store"].analyze(quotes, sessions, now)
    finally:
        quotes.close()


def _probe_gaps(runtime_root, secret_path, modules, limit, now):
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials)
    stream_path = os.path.join(runtime_root, "stream-health.sqlite3")
    ledger = modules["runtime"].open_read_connection(stream_path)
    try:
        head, event_count = modules["stream_health"].verify(ledger)
        gaps = modules["stream_health"].all_open_gaps(ledger, limit)
    finally:
        ledger.close()
    results = []
    for gap in gaps:
        segments = []
        for first in range(gap.first_minute, gap.last_minute + 1, 30):
            last = min(first + 29, gap.last_minute)
            try:
                segments.append(modules["alpaca_minute"].probe_gap(
                    gap.symbol, first, last, credentials,
                    modules["alpaca_fetch"].urllib_sender,
                    lambda: datetime.datetime.now(datetime.timezone.utc),
                    modules["alpaca_stream"], modules["alpaca_fetch"]))
            except modules["alpaca_minute"].MinuteRepairError:
                segments.append({"symbol": gap.symbol, "first_minute": first,
                                 "last_minute": last, "status": "PROBE_FAILED"})
        results.append({"symbol": gap.symbol, "first_minute": gap.first_minute,
                        "last_minute": gap.last_minute, "segments": segments})
    return {"scope": "GET_ONLY_IEX_DIAGNOSTIC", "observed_at": now.isoformat(),
            "source_ledger_head": head, "source_ledger_events": event_count,
            "gap_count": len(gaps), "gaps": results,
            "gate_effect": "NONE"}


def _risk_anchor(runtime_root, modules):
    profile = os.path.dirname(runtime_root)
    key_path = os.path.join(profile, "secrets", "risk-key.dpapi")
    anchor_path = os.path.join(profile, "evidence", "anchors", "risk.head")
    key_store = modules["owner_permit_secret"]
    if not os.path.exists(anchor_path):
        key_store.ensure(key_path, modules["secret_store"])
    anchor = modules["risk_ledger"].RiskAnchor(
        anchor_path, key_store.load(key_path, modules["secret_store"]))
    return anchor


def main(argv=None):
    parser = argparse.ArgumentParser(description="QIE local paper operator")
    parser.add_argument("--runtime-root")
    parser.add_argument("--secret-path")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("credentials-set")
    commands.add_parser("credentials-import-environment")
    commands.add_parser("credentials-status")
    commands.add_parser("operator-access-show")
    validate = commands.add_parser("alpaca-validate-readonly")
    validate.add_argument("--symbol", action="append", default=[])
    stream = commands.add_parser("stream-observe")
    stream.add_argument("--symbol", action="append", required=True)
    stream.add_argument("--duration-seconds", type=int, default=180)
    stream.add_argument("--evidence-root")
    repair = commands.add_parser("stream-repair-gaps")
    repair.add_argument("--limit", type=int, default=100)
    probe = commands.add_parser("stream-probe-gaps")
    probe.add_argument("--limit", type=int, default=100)
    probe.add_argument("--evidence-root")
    dry = commands.add_parser("paper-dry-run")
    dry.add_argument("--proposal", required=True)
    dry.add_argument("--evidence-root")
    commands.add_parser("status")
    commands.add_parser("research-status")
    commands.add_parser("quote-quality")
    dashboard_command = commands.add_parser("dashboard")
    dashboard_command.add_argument("--port", type=int, default=48765)
    kill = commands.add_parser("kill-switch")
    kill.add_argument("--reason", required=True)
    permit_command = commands.add_parser("owner-permit-issue")
    permit_command.add_argument("--recommendation-hash", required=True)
    commands.add_parser("recover")
    cancel = commands.add_parser("cancel-unfilled")
    cancel.add_argument("--intent-id", required=True)
    args = parser.parse_args(argv)
    modules = _modules()
    secret_path = args.secret_path or modules["secret_store"].default_path()
    runtime_root = modules["runtime"].operator_root(args.runtime_root)
    if args.command == "credentials-set":
        key_id = input("Alpaca Paper key ID: ").strip()
        secret = getpass.getpass("Alpaca Paper secret: ")
        if not key_id:
            print("ERROR: el Key ID está vacío. Vuelve a ejecutar el comando y pega el valor PK... completo.")
            return 2
        if not secret.strip():
            print("ERROR: el Secret Key está vacío. El campo no muestra caracteres mientras escribes o pegas.")
            return 2
        modules["secret_store"].save(secret_path, key_id, secret)
        print("Alpaca Paper credentials stored with Windows DPAPI.")
        return 0
    if args.command == "credentials-import-environment":
        modules["secret_store"].save_from_environment(secret_path)
        print("Alpaca Paper credentials imported and stored with Windows DPAPI.")
        return 0
    if args.command == "credentials-status":
        print(json.dumps({"configured": _credentials_ready(secret_path, modules),
                          "path": secret_path}, sort_keys=True))
        return 0
    if args.command == "operator-access-show":
        access_path = modules["operator_access"].default_path()
        modules["operator_access"].ensure(access_path, modules["secret_store"])
        print(modules["operator_access"].load(access_path, modules["secret_store"]))
        return 0
    if args.command == "stream-observe":
        print(json.dumps(_observe_stream(
            args, runtime_root, secret_path, modules,
            lambda: datetime.datetime.now(datetime.timezone.utc),
        ), sort_keys=True, indent=2))
        return 0
    if args.command == "stream-repair-gaps":
        credentials = modules["secret_store"].load(
            secret_path, modules["config"].Credentials)
        with modules["process_lock"].ProcessLock(
                os.path.join(runtime_root, "qie-stream.lock")):
            result = modules["gap_recovery"].recover(
                runtime_root, credentials, modules, limit=args.limit)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    if args.command == "stream-probe-gaps":
        report = _probe_gaps(
            runtime_root, secret_path, modules, args.limit,
            datetime.datetime.now(datetime.timezone.utc))
        artifact = modules["artifact_io"].persist(
            args.evidence_root or os.path.join(os.path.dirname(runtime_root), "evidence"),
            "iex-gap-probe", report)
        print(json.dumps({"report": report, "artifact": artifact},
                         sort_keys=True, indent=2))
        return 0
    if args.command == "alpaca-validate-readonly":
        credentials = modules["secret_store"].load(
            secret_path, modules["config"].Credentials,
        )
        report = modules["read_only_validation"].collect(
            credentials, tuple(args.symbol or ["SPY"]),
            modules["config"].research_network_config(True),
            modules["alpaca_client"].urllib_sender,
            modules["alpaca_client"], modules["snapshots"],
            datetime.datetime.now(datetime.timezone.utc), (),
        )
        print(json.dumps(
            modules["read_only_validation"].redacted_dict(report),
            sort_keys=True, indent=2,
        ))
        return 0
    if args.command == "research-status":
        print(json.dumps(modules["research_supervisor"].snapshot(
            runtime_root, os.path.join(os.path.dirname(runtime_root), "evidence"),
            modules, datetime.datetime.now(datetime.timezone.utc)),
            sort_keys=True, indent=2))
        return 0
    if args.command == "quote-quality":
        print(json.dumps(_quote_quality(
            runtime_root, modules, datetime.datetime.now(datetime.timezone.utc)),
            sort_keys=True, indent=2))
        return 0
    if args.command == "owner-permit-issue" and not PAPER_POLICY_APPROVED:
        raise ValueError("paper program has not passed owner-approved checkpoints")
    if args.command == "kill-switch":
        # Neither OMS damage nor a dashboard lock can prevent a safety stop.
        os.makedirs(runtime_root, exist_ok=True)
        risk = modules["risk_ledger"].connect(os.path.join(runtime_root, "risk.sqlite3"))
        try:
            at = datetime.datetime.now(datetime.timezone.utc)
            ledger = modules["risk_ledger"]
            ledger.emergency_latch(risk, args.reason, at)
            if ledger.is_enrolled(risk):
                try:
                    ledger.bind_anchor(risk, _risk_anchor(runtime_root, modules))
                    ledger.activate_kill_switch(risk, args.reason, at)
                except (ValueError, RuntimeError, OSError):
                    print("Stop latched. Risk history needs manual reconciliation.", file=sys.stderr)
        finally:
            risk.close()
        print("Paper kill switch activated. It cannot be cleared from this CLI.")
        return 0
    item = modules["runtime"].open_runtime(
        runtime_root, modules["oms"], modules["reservations"],
        modules["risk_ledger"], modules["observability"], modules["performance"],
    )
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        anchor = _risk_anchor(runtime_root, modules)
        modules["risk_ledger"].bind_anchor(item.risk, anchor, initialize=True)
        lock_path = os.path.join(runtime_root, "qie-paper.lock")
        if args.command == "paper-dry-run":
            with modules["process_lock"].ProcessLock(lock_path):
                result = _run_paper_dry(args, item, secret_path, now, modules)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "owner-permit-issue":
            release = modules["reservations"].permit_release(
                item.reservations, args.recommendation_hash, now, modules["oms"],
            )
            if not sys.stdin.isatty():
                raise ValueError("owner permit requires an interactive terminal")
            print(modules["oms"]._canonical(release))
            phrase = "AUTORIZO PAPER QIE %s" % release.recommendation_hash[:12]
            reply = input("Escribe exactamente '%s' para una orden paper: " % phrase)
            if reply != phrase:
                raise ValueError("owner did not approve this exact paper recommendation")
            key_path = modules["owner_permit_secret"].default_path()
            modules["owner_permit_secret"].ensure(key_path, modules["secret_store"])
            key = modules["owner_permit_secret"].load(key_path, modules["secret_store"])
            permit = modules["oms"].create_owner_permit(
                release, reply, datetime.datetime.now(datetime.timezone.utc), key,
            )
            modules["oms"].build_intent(release, permit, permit.approved_at, key)
            permit_path = os.path.join(runtime_root, "owner-permit-" + permit.nonce + ".dpapi")
            descriptor = os.open(permit_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as target:
                target.write(modules["owner_permit_secret"].seal_permit(
                    permit, modules["secret_store"]))
                target.flush()
                os.fsync(target.fileno())
            print("One-use paper permit stored at " + permit_path)
            return 0
        if args.command == "recover":
            credentials = modules["secret_store"].load(
                secret_path, modules["config"].Credentials,
            )
            with modules["process_lock"].ProcessLock(lock_path):
                results = modules["recovery"].reconcile_all(
                    item.oms, modules["config"].research_network_config(True),
                    credentials, modules["alpaca_client"].urllib_sender, now,
                    modules, runtime=item,
                )
            print(json.dumps([result._asdict() for result in results],
                             sort_keys=True, indent=2))
            return 0
        if args.command == "cancel-unfilled":
            raise ValueError("paper cancellation disabled in research mode")
        provider = lambda: modules["runtime"].dashboard_state(
            item, _flags(
                secret_path, runtime_root, modules,
                datetime.datetime.now(datetime.timezone.utc),
            ), datetime.datetime.now(datetime.timezone.utc),
            modules["oms"], modules["risk_ledger"],
            modules["observability"], modules["performance"],
        )
        if args.command == "status":
            print(json.dumps(provider(), sort_keys=True, indent=2))
            return 0
        def dashboard_provider():
            view = modules["runtime"].open_read_runtime(
                runtime_root, risk_module=modules["risk_ledger"], anchor=anchor)
            try:
                now = datetime.datetime.now(datetime.timezone.utc)
                return modules["runtime"].dashboard_state(
                    view, _flags(secret_path, runtime_root, modules, now), now,
                    modules["oms"], modules["risk_ledger"],
                    modules["observability"], modules["performance"])
            finally:
                modules["runtime"].close_runtime(view)
        print("QIE Paper Console: http://127.0.0.1:%d" % args.port)
        with modules["process_lock"].ProcessLock(lock_path):
            observation_path = os.path.join(runtime_root, "paper-observation.json")
            chart_path = os.path.join(runtime_root, "chart-history.json")
            quote_path = os.path.join(runtime_root, "quote-observation.json")
            access_path = modules["operator_access"].default_path()
            modules["operator_access"].ensure(access_path, modules["secret_store"])
            observer_stop = threading.Event()
            observer = threading.Thread(
                target=modules["paper_observation"].observe_forever,
                args=(observer_stop, observation_path, secret_path, modules),
                daemon=True, name="qie-paper-observer",
            )
            chart_observer = threading.Thread(
                target=modules["chart_history"].observe_forever,
                args=(observer_stop, chart_path, secret_path, modules),
                daemon=True, name="qie-chart-history",
            )
            quote_observer = threading.Thread(
                target=modules["quote_observation"].observe_forever,
                args=(observer_stop, quote_path, secret_path, modules),
                daemon=True, name="qie-iex-quotes",
            )
            research_observer = threading.Thread(
                target=modules["research_supervisor"].observe_forever,
                args=(observer_stop, runtime_root,
                      os.path.join(os.path.dirname(runtime_root), "evidence"),
                      secret_path, modules),
                daemon=True, name="qie-research-supervisor",
            )
            directory_observer = threading.Thread(
                target=modules["research_supervisor"].observe_listings,
                args=(observer_stop, runtime_root,
                      os.path.join(os.path.dirname(runtime_root), "evidence"),
                      secret_path, modules),
                daemon=True, name="qie-listings",
            )
            directory_observer.start()
            observer.start()
            chart_observer.start()
            quote_observer.start()
            research_observer.start()
            try:
                modules["dashboard"].serve(
                    dashboard_provider, port=args.port,
                    evidence_provider=lambda: _dashboard_evidence(runtime_root, modules),
                    bars_provider=lambda symbol: modules["dashboard_reads"].bars(
                        runtime_root, symbol, modules["stream_health"]),
                    audit_provider=lambda before: modules["dashboard_reads"].audit(
                        runtime_root, modules["observability"], before),
                    paper_provider=lambda: modules["paper_observation"].snapshot(
                        observation_path, datetime.datetime.now(datetime.timezone.utc)),
                    chart_provider=lambda symbol, timeframe: modules["chart_history"].project(
                        chart_path, symbol, timeframe),
                    chart_summary_provider=lambda: modules["chart_history"].summary(chart_path),
                    quote_provider=lambda: modules["quote_observation"].snapshot(
                        quote_path, datetime.datetime.now(datetime.timezone.utc)),
                    research_provider=lambda: modules["research_supervisor"].snapshot(
                        runtime_root, os.path.join(os.path.dirname(runtime_root), "evidence"),
                        modules, datetime.datetime.now(datetime.timezone.utc)),
                    private_auth=lambda candidate: modules["operator_access"].verify(
                        access_path, modules["secret_store"], candidate),
                    private_provider=lambda: modules["paper_private"].capture(
                        secret_path, modules, datetime.datetime.now(datetime.timezone.utc)),
                    error_log_path=os.path.join(runtime_root, "dashboard-http-errors.jsonl"),
                    public_host=os.environ.get("QIE_PANEL_HOST") or None,
                )
            finally:
                observer_stop.set()
                observer.join(timeout=10)
                chart_observer.join(timeout=10)
                quote_observer.join(timeout=10)
                research_observer.join(timeout=10)
                directory_observer.join(timeout=10)
        return 0
    finally:
        modules["runtime"].close_runtime(item)


if __name__ == "__main__":
    raise SystemExit(main())
