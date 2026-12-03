#!/usr/bin/env python3
"""Background GET-only Alpaca Paper observation for the local dashboard."""

import datetime
import json
import os
import tempfile
import time


SCHEMA = "qie.paper-observation.v1"
SYMBOLS = ("SPY", "AAPL", "MSFT", "NVDA", "QQQ")


def capture(secret_path, modules, now):
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials,
    )
    report = modules["read_only_validation"].collect(
        credentials, SYMBOLS,
        modules["config"].research_network_config(True),
        modules["alpaca_client"].urllib_sender,
        modules["alpaca_client"], modules["snapshots"], now, (),
    )
    return modules["read_only_validation"].redacted_dict(report)


def _write(path, document):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".paper-observation-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump(document, target, sort_keys=True, separators=(",", ":"))
            target.flush()
            os.fsync(target.fileno())
        for attempt in range(6):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def record_success(path, report):
    if not isinstance(report, dict) or set(report) != {
            "status", "captured_at", "account_status", "account_blocked",
            "market_open", "next_close", "assets", "open_order_count",
            "broker_position_count", "positions_match", "evidence_hash"}:
        raise ValueError("paper observation projection is invalid")
    _write(path, {"schema_version": SCHEMA, "report": report,
                  "last_error_at": None})


def record_failure(path, now):
    previous = _read_document(path)
    _write(path, {"schema_version": SCHEMA,
                  "report": previous.get("report") if previous else None,
                  "last_error_at": now.isoformat()})


def _read_document(path):
    try:
        with open(path, "r", encoding="utf-8") as source:
            document = json.load(source)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA:
        return None
    return document


def snapshot(path, now):
    document = _read_document(path)
    report = document.get("report") if document else None
    if not isinstance(report, dict):
        return {"available": False, "fresh": False, "age_seconds": None,
                "last_error_at": document.get("last_error_at") if document else None,
                "report": None}
    try:
        captured = datetime.datetime.fromisoformat(report["captured_at"])
        age = max(0, int((now - captured).total_seconds()))
    except (KeyError, TypeError, ValueError):
        return {"available": False, "fresh": False, "age_seconds": None,
                "last_error_at": None, "report": None}
    threshold = 90 if report.get("market_open") else 360
    return {"available": True, "fresh": age <= threshold,
            "age_seconds": age, "last_error_at": document.get("last_error_at"),
            "report": report}


def observe_forever(stop, path, secret_path, modules):
    while not stop.is_set():
        now = datetime.datetime.now(datetime.timezone.utc)
        try:
            report = capture(secret_path, modules, now)
            record_success(path, report)
            interval = 60 if report["market_open"] else 300
        except Exception:
            # Never persist exception text: a transport could echo private data.
            try:
                record_failure(path, now)
            except OSError:
                # Keep the last complete report and retry on the next cycle.
                pass
            interval = 60
        stop.wait(interval)
