#!/usr/bin/env python3
"""Safe local operator commands for QIE paper infrastructure."""

import argparse
import datetime
import getpass
import importlib.util
import json
import os


HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location("qie_operator_" + name,
                                                  os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _modules():
    names = ("config", "secret_store", "runtime", "oms", "reservations",
             "risk_ledger", "observability", "performance", "dashboard",
             "alpaca_client", "snapshots", "read_only_validation",
             "readiness_registry", "execution", "bracket_reconciliation",
             "recovery", "process_lock")
    return {name: _load(name) for name in names}


def _credentials_ready(secret_path, modules):
    try:
        modules["secret_store"].load(secret_path, modules["config"].Credentials)
    except Exception:
        return False
    return True


def _flags(secret_path, runtime_root, modules, now):
    os.makedirs(runtime_root, exist_ok=True)
    connection = modules["readiness_registry"].connect(
        os.path.join(runtime_root, "readiness.sqlite3"),
    )
    try:
        return modules["readiness_registry"].external_flags(
            connection, _credentials_ready(secret_path, modules), True, now,
        )
    finally:
        connection.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="QIE local paper operator")
    parser.add_argument("--runtime-root")
    parser.add_argument("--secret-path")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("credentials-set")
    commands.add_parser("credentials-import-environment")
    commands.add_parser("credentials-status")
    validate = commands.add_parser("alpaca-validate-readonly")
    validate.add_argument("--symbol", action="append", default=[])
    commands.add_parser("status")
    dashboard_command = commands.add_parser("dashboard")
    dashboard_command.add_argument("--port", type=int, default=49153)
    kill = commands.add_parser("kill-switch")
    kill.add_argument("--reason", required=True)
    commands.add_parser("recover")
    cancel = commands.add_parser("cancel-unfilled")
    cancel.add_argument("--intent-id", required=True)
    args = parser.parse_args(argv)
    modules = _modules()
    secret_path = args.secret_path or modules["secret_store"].default_path()
    runtime_root = args.runtime_root or modules["runtime"].default_root()
    if args.command == "credentials-set":
        key_id = input("Alpaca Paper key ID: ").strip()
        secret = getpass.getpass("Alpaca Paper secret: ")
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
    item = modules["runtime"].open_runtime(
        runtime_root, modules["oms"], modules["reservations"],
        modules["risk_ledger"], modules["observability"], modules["performance"],
    )
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        lock_path = os.path.join(runtime_root, "qie-paper.lock")
        if args.command == "kill-switch":
            with modules["process_lock"].ProcessLock(lock_path):
                modules["risk_ledger"].activate_kill_switch(
                    item.risk, args.reason, now,
                )
            print("Paper kill switch activated. It cannot be cleared from this CLI.")
            return 0
        if args.command == "recover":
            credentials = modules["secret_store"].load(
                secret_path, modules["config"].Credentials,
            )
            with modules["process_lock"].ProcessLock(lock_path):
                results = modules["recovery"].reconcile_all(
                    item.oms, modules["config"].research_network_config(True),
                    credentials, modules["alpaca_client"].urllib_sender, now,
                    modules,
                )
            print(json.dumps([result._asdict() for result in results],
                             sort_keys=True, indent=2))
            return 0
        if args.command == "cancel-unfilled":
            credentials = modules["secret_store"].load(
                secret_path, modules["config"].Credentials,
            )
            with modules["process_lock"].ProcessLock(lock_path):
                state = modules["execution"].cancel_unfilled_entry(
                    args.intent_id, modules["config"].execution_config(True, True),
                    credentials, modules["oms"], modules["alpaca_client"],
                    item.oms, modules["alpaca_client"].urllib_sender, now,
                )
            print(json.dumps({"intent_id": state.intent.intent_id,
                              "status": state.status.value}, sort_keys=True))
            return 0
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
        print("QIE Paper Console: http://127.0.0.1:%d" % args.port)
        with modules["process_lock"].ProcessLock(lock_path):
            modules["dashboard"].serve(provider, port=args.port)
        return 0
    finally:
        modules["runtime"].close_runtime(item)


if __name__ == "__main__":
    raise SystemExit(main())
