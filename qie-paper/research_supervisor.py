#!/usr/bin/env python3
"""GET/WebSocket-only market observation and public, redacted progress."""

import datetime
import concurrent.futures
import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import time


SCHEMA = "qie.research-supervisor.v1"
SYMBOLS = ("SPY", "AAPL", "MSFT", "NVDA", "QQQ")
AVAILABILITY_MAX_WAIT_SECONDS = 895
UTC = datetime.timezone.utc


class _CollectionStopped(RuntimeError):
    pass


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None:
        raise ValueError("supervisor clock is invalid")
    return value.astimezone(UTC)


def _valid_symbol_failures(value):
    return (isinstance(value, dict) and set(value) == set(SYMBOLS)
            and all(isinstance(item, dict) and set(item) == {"count", "error_class"}
                    and isinstance(item["count"], int)
                    and not isinstance(item["count"], bool)
                    and 0 <= item["count"] <= 3
                    and (item["error_class"] is None or
                         (isinstance(item["error_class"], str)
                          and item["error_class"].isidentifier()))
                    for item in value.values()))


def _write(path, state, now, error_class=None, symbol_failures=None):
    allowed = {"LISTINGS_CAPTURED", "LISTINGS_RETRY", "LISTINGS_FAILED",
               "WAITING_FOR_CALENDAR", "WAITING_FOR_SESSION",
               "WAITING_FOR_CREDENTIALS", "STREAM_ACTIVE", "STREAM_RETRY",
               "AVAILABILITY_ACTIVE", "AVAILABILITY_RETRY", "AVAILABILITY_PAUSED"}
    if (state not in allowed or (symbol_failures is not None and
                                 not _valid_symbol_failures(symbol_failures)) or
            (error_class is not None and
             (not isinstance(error_class, str) or
              not error_class.isidentifier()))):
        raise ValueError("supervisor state is invalid")
    document = {"schema_version": SCHEMA, "state": state,
                "observed_at": _utc(now).isoformat(), "error_class": error_class}
    if symbol_failures is not None:
        document["symbol_failures"] = symbol_failures
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".qie-supervisor-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump(document, target, sort_keys=True, separators=(",", ":"))
            target.flush()
            os.fsync(target.fileno())
        for attempt in range(6):
            try:
                os.replace(temporary, path)
                return True
            except PermissionError:
                if attempt == 5:
                    # Preserve the last complete state; do not kill the worker.
                    return False
                time.sleep(0.02 * (attempt + 1))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _state(path, now):
    try:
        with open(path, encoding="utf-8") as source:
            value = json.load(source)
        if value.get("schema_version") != SCHEMA:
            raise ValueError("unknown supervisor state")
        symbol_failures = value.get("symbol_failures")
        if symbol_failures is not None and not _valid_symbol_failures(symbol_failures):
            raise ValueError("invalid collector diagnostics")
        observed = _utc(datetime.datetime.fromisoformat(value["observed_at"]))
        return {"state": value["state"], "observed_at": observed.isoformat(),
                "fresh": 0 <= (_utc(now) - observed).total_seconds() <= 150,
                "error_class": value.get("error_class"),
                "symbol_failures": symbol_failures or {}}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return {"state": "NOT_RUNNING", "observed_at": None,
                "fresh": False, "error_class": None, "symbol_failures": {}}


def calendar_window(runtime_root, modules, now):
    """Use only the hash-verified calendar; never infer a session from weekdays."""
    now = _utc(now)
    path = os.path.join(runtime_root, "readiness.sqlite3")
    if not os.path.isfile(path):
        return None, None
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA query_only=ON")
    try:
        item = modules["readiness_registry"].latest(connection, now).get("CALENDAR")
    finally:
        connection.close()
    if not item or not item["valid"] or item["status"] != "VERIFIED":
        return None, None
    document, digest = modules["artifact_io"].load(item["artifact_path"])
    if digest != item["artifact_hash"] or document.get("schema_version") != modules["market_clock"].CALENDAR_SCHEMA:
        raise ValueError("calendar evidence is invalid")
    current, next_session = None, None
    for row in document["sessions"]:
        start = _utc(datetime.datetime.fromisoformat(row["open_at"]))
        end = _utc(datetime.datetime.fromisoformat(row["close_at"]))
        if start >= end:
            raise ValueError("calendar session is invalid")
        if start <= now < end:
            current = (start, end)
        elif start > now and (next_session is None or start < next_session[0]):
            next_session = (start, end)
    return current, next_session


def refresh_calendar(runtime_root, evidence_root, secret_path, modules, now):
    """Refresh a bounded calendar from Alpaca Paper using GET only."""
    now = _utc(now)
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials)
    response = modules["alpaca_client"].execute(
        modules["config"].research_network_config(True), credentials,
        modules["alpaca_client"].calendar_request(
            now.date().isoformat(),
            (now.date() + datetime.timedelta(days=45)).isoformat()),
        modules["alpaca_client"].urllib_sender)
    calendar = modules["alpaca_calendar"].parse_snapshot(
        response.payload, response.response_hash, now, modules["market_clock"])
    artifact = modules["artifact_io"].persist(evidence_root, "calendar", calendar)
    connection = modules["readiness_registry"].connect(
        os.path.join(runtime_root, "readiness.sqlite3"))
    try:
        modules["readiness_registry"].record(
            connection, "CALENDAR", "VERIFIED", artifact["content_hash"],
            artifact["path"], now, {"sessions": len(calendar.sessions)})
    finally:
        connection.close()
    return len(calendar.sessions)


def fx_due(runtime_root, modules, now):
    path = os.path.join(runtime_root, "readiness.sqlite3")
    if not os.path.isfile(path):
        return True
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA query_only=ON")
    try:
        item = modules["readiness_registry"].latest(connection, now).get("FX")
    finally:
        connection.close()
    return (not item or not item["valid"] or
            (_utc(now) - _utc(datetime.datetime.fromisoformat(
                item["observed_at"]))).total_seconds() >= 86400)


def refresh_fx(runtime_root, evidence_root, modules, now):
    """Refresh official ECB USD/EUR evidence without a broker write."""
    now = _utc(now)
    snapshot = modules["ecb_fx"].fetch(
        modules["ecb_fx"].urllib_sender, lambda: now)
    selected = modules["ecb_fx"].rate_at(snapshot, now)
    artifact = modules["artifact_io"].persist(evidence_root, "fx", snapshot)
    connection = modules["readiness_registry"].connect(
        os.path.join(runtime_root, "readiness.sqlite3"))
    try:
        modules["readiness_registry"].record(
            connection, "FX", "VERIFIED", artifact["content_hash"],
            artifact["path"], now,
            {"provider": "ECB", "event_at": selected.event_at.isoformat()},
            expires_at=selected.event_at + modules["ecb_fx"].MAX_AGE)
    finally:
        connection.close()


def _availability_progress(evidence_root, modules):
    path = os.path.join(evidence_root, "availability-observations.sqlite3")
    result = {"status": "NO_OBSERVATIONS", "observation_count": 0,
              "session_count": 0, "symbol_count": 0,
              "required_observations": 100, "required_sessions": 5,
              "model_delay_seconds": None,
              "by_symbol": [{"symbol": symbol, "observations": 0, "sessions": 0}
                            for symbol in SYMBOLS]}
    if not os.path.isfile(path):
        return result
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA query_only=ON")
    try:
        observations = modules["availability_store"].all_observations(
            connection, modules["availability_probe"])
    finally:
        connection.close()
    if observations:
        evidence = modules["availability_probe"].build_evidence(observations)
        result["by_symbol"] = [
            {"symbol": symbol,
             "observations": sum(item.symbol == symbol for item in observations),
             "sessions": len({item.event_start.date() for item in observations
                              if item.symbol == symbol})}
            for symbol in SYMBOLS
        ]
        result.update(status=evidence.status,
                      observation_count=evidence.observation_count,
                      session_count=evidence.session_count,
                      symbol_count=evidence.symbol_count,
                      model_delay_seconds=evidence.model_delay_seconds)
    return result


def _stream_progress(runtime_root, modules, now):
    result = {"status": "NOT_OBSERVED", "bar_count": 0,
              "open_gap_count": 0, "unresolved_gap_count_total": 0,
              "last_event_at": None}
    path = os.path.join(runtime_root, "stream-health.sqlite3")
    if not os.path.isfile(path):
        return result
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA query_only=ON")
    try:
        health = modules["stream_health"].health(connection, now)
        unresolved = connection.execute(
            "SELECT COUNT(*) FROM stream_gaps WHERE status='OPEN'",
        ).fetchone()[0]
    finally:
        connection.close()
    return {"status": health.status, "bar_count": health.bar_count,
            "open_gap_count": len(health.open_gaps),
            "unresolved_gap_count_total": unresolved,
            "last_event_at": health.last_event_at.isoformat()
            if health.last_event_at else None}


def snapshot(runtime_root, evidence_root, modules, now):
    now = _utc(now)
    try:
        current, next_session = calendar_window(runtime_root, modules, now)
        calendar = {"status": "VERIFIED", "open_now": current is not None,
                    "session_close": current[1].isoformat() if current else None,
                    "next_open": next_session[0].isoformat() if next_session else None}
        if current is None and next_session is None:
            calendar["status"] = "UNAVAILABLE_OR_EXPIRED"
    except (ValueError, KeyError, TypeError, sqlite3.DatabaseError):
        calendar = {"status": "INVALID", "open_now": False,
                    "session_close": None, "next_open": None}
    try:
        availability = _availability_progress(evidence_root, modules)
    except (ValueError, sqlite3.DatabaseError):
        availability = {"status": "INVALID", "observation_count": None,
                        "session_count": None, "symbol_count": None,
                        "required_observations": 100, "required_sessions": 5,
                        "model_delay_seconds": None, "by_symbol": []}
    try:
        stream = _stream_progress(runtime_root, modules, now)
    except (ValueError, sqlite3.DatabaseError):
        stream = {"status": "INVALID", "bar_count": None,
                  "open_gap_count": None, "unresolved_gap_count_total": None,
                  "last_event_at": None}
    return {"schema_version": SCHEMA, "observed_at": now.isoformat(),
            "calendar": calendar, "availability": availability,
            "stream": stream,
            "supervisor": _state(os.path.join(runtime_root, "research-supervisor.json"), now),
            "collector": _state(os.path.join(runtime_root, "availability-collector.json"), now)}


def _register_availability(evidence_root, runtime_root, modules, now):
    connection = modules["availability_store"].connect(
        os.path.join(evidence_root, "availability-observations.sqlite3"))
    try:
        observations = modules["availability_store"].all_observations(
            connection, modules["availability_probe"])
    finally:
        connection.close()
    evidence = modules["availability_probe"].build_evidence(observations)
    if evidence.status != "EMPIRICALLY_VERIFIED":
        return
    try:
        path = modules["availability_probe"].persist(evidence_root, evidence)
    except modules["availability_probe"].AvailabilityProbeError:
        path = os.path.join(evidence_root, "availability-" + evidence.evidence_hash + ".json")
        modules["availability_probe"].load(path)
    with open(path, "rb") as source:
        digest = hashlib.sha256(source.read()).hexdigest()
    readiness = modules["readiness_registry"].connect(
        os.path.join(runtime_root, "readiness.sqlite3"))
    try:
        latest = modules["readiness_registry"].latest(readiness, now).get("AVAILABILITY")
        if latest and latest["artifact_hash"] == digest and latest["valid"]:
            return
        modules["readiness_registry"].record(
            readiness, "AVAILABILITY", evidence.status, digest, path, now,
            {"observations": evidence.observation_count,
             "sessions": evidence.session_count,
             "symbols": sorted({item.symbol for item in evidence.observations})})
    finally:
        readiness.close()


def _collect_availability(stop, runtime_root, evidence_root, credentials, modules,
                          session_open, session_close):
    path = os.path.join(runtime_root, "availability-collector.json")
    os.makedirs(evidence_root, exist_ok=True)

    def interruptible_sleep(seconds):
        if stop.wait(seconds):
            raise _CollectionStopped()

    failures = {symbol: 0 for symbol in SYMBOLS}
    last_errors = {symbol: None for symbol in SYMBOLS}

    def diagnostics():
        return {symbol: {"count": failures[symbol],
                         "error_class": last_errors[symbol]} for symbol in SYMBOLS}

    while not stop.is_set():
        active_symbols = [symbol for symbol in SYMBOLS if failures[symbol] < 3]
        if not active_symbols:
            _write(path, "AVAILABILITY_PAUSED", datetime.datetime.now(UTC),
                   next((last_errors[symbol] for symbol in SYMBOLS
                         if last_errors[symbol] is not None), None), diagnostics())
            return
        now = datetime.datetime.now(UTC)
        start = modules["availability_collector"].next_five_minute_event_start(now)
        if (start < session_open or
                start + datetime.timedelta(minutes=5, seconds=AVAILABILITY_MAX_WAIT_SECONDS)
                >= session_close):
            return
        _write(path, "AVAILABILITY_ACTIVE", now, symbol_failures=diagnostics())
        if stop.wait(max(0, (start - now).total_seconds())):
            return
        def observe(symbol):
            return modules["availability_collector"].observe(
                symbol, start, credentials, modules["alpaca_fetch"].urllib_sender,
                lambda: datetime.datetime.now(UTC), interruptible_sleep,
                modules["alpaca_adapter"], modules["alpaca_fetch"],
                modules["availability_probe"], polling_interval_seconds=5,
                maximum_wait_seconds=AVAILABILITY_MAX_WAIT_SECONDS,
            )

        with concurrent.futures.ThreadPoolExecutor(
                max_workers=len(active_symbols), thread_name_prefix="qie-availability") as pool:
            futures = {pool.submit(observe, symbol): symbol
                       for symbol in active_symbols}
            for future in concurrent.futures.as_completed(futures):
                symbol = futures[future]
                try:
                    observation = future.result()
                    connection = modules["availability_store"].connect(
                        os.path.join(evidence_root, "availability-observations.sqlite3"))
                    try:
                        modules["availability_store"].add(
                            connection, observation, modules["availability_probe"])
                    finally:
                        connection.close()
                    failures[symbol] = 0
                    last_errors[symbol] = None
                except _CollectionStopped:
                    return
                except Exception as exc:
                    failures[symbol] += 1
                    last_errors[symbol] = exc.__class__.__name__
                    _write(path, "AVAILABILITY_RETRY", datetime.datetime.now(UTC),
                           exc.__class__.__name__, diagnostics())
        try:
            _register_availability(evidence_root, runtime_root, modules,
                                   datetime.datetime.now(UTC))
        except Exception as exc:
            _write(path, "AVAILABILITY_RETRY", datetime.datetime.now(UTC),
                   exc.__class__.__name__, diagnostics())


def observe_listings(stop, runtime_root, evidence_root, secret_path, modules, clock=None):
    """Independent pre-open worker. Never delays streams or sends orders."""
    clock = clock or (lambda: datetime.datetime.now(UTC))
    path = os.path.join(runtime_root, "listing-observer.json")
    history = modules["listing_history"]
    completed = day = retry_at = None
    attempts = 0
    while not stop.is_set():
        now = _utc(clock())
        if day != now.date():
            day, attempts, retry_at = now.date(), 0, now
        if completed != day and attempts < 3 and now >= retry_at:
            try:
                current, upcoming = calendar_window(runtime_root, modules, now)
                if (current is None and upcoming and upcoming[0].date() == day
                        and 600 <= (upcoming[0] - now).total_seconds() <= 7200):
                    attempts += 1
                    retry_at = now + datetime.timedelta(minutes=15)
                    if not history.has_day(evidence_root, day):
                        history.collect(evidence_root, secret_path, modules, clock)
                    history.as_of(evidence_root, clock(), modules["artifact_io"])
                    completed = day
                    _write(path, "LISTINGS_CAPTURED", clock())
            except Exception as exc:
                _write(path, "LISTINGS_FAILED" if attempts >= 3 else "LISTINGS_RETRY",
                       clock(), exc.__class__.__name__)
        stop.wait(60)


def observe_forever(stop, runtime_root, evidence_root, secret_path, modules):
    """Watch a verified exchange calendar; never call an order endpoint."""
    path = os.path.join(runtime_root, "research-supervisor.json")
    last_calendar_attempt = None
    last_fx_attempt = None
    while not stop.is_set():
        now = datetime.datetime.now(UTC)
        if last_fx_attempt is None or (now - last_fx_attempt).total_seconds() >= 21600:
            last_fx_attempt = now
            try:
                if fx_due(runtime_root, modules, now):
                    refresh_fx(runtime_root, evidence_root, modules, now)
            except Exception:
                # FX never makes a blocked trading gate pass by itself.
                pass
        try:
            current, unused_next = calendar_window(runtime_root, modules, now)
        except Exception as exc:
            _write(path, "WAITING_FOR_CALENDAR", now, exc.__class__.__name__)
            stop.wait(60)
            continue
        if current is None:
            _write(path, "WAITING_FOR_SESSION" if unused_next else
                   "WAITING_FOR_CALENDAR", now)
            if unused_next is None and (last_calendar_attempt is None or
                    (now - last_calendar_attempt).total_seconds() >= 21600):
                last_calendar_attempt = now
                try:
                    refresh_calendar(runtime_root, evidence_root, secret_path,
                                     modules, now)
                    continue
                except Exception as exc:
                    _write(path, "WAITING_FOR_CALENDAR", datetime.datetime.now(UTC),
                           exc.__class__.__name__)
            stop.wait(60)
            continue
        start, end = current
        try:
            credentials = modules["secret_store"].load(
                secret_path, modules["config"].Credentials)
        except Exception as exc:
            _write(path, "WAITING_FOR_CREDENTIALS", now, exc.__class__.__name__)
            stop.wait(60)
            continue
        collector_stop = threading.Event()
        collector_state = _state(
            os.path.join(runtime_root, "availability-collector.json"), now)
        paused_this_session = (collector_state["state"] == "AVAILABILITY_PAUSED"
                               and collector_state["observed_at"] is not None
                               and datetime.datetime.fromisoformat(
                                   collector_state["observed_at"]) >= start)
        collector = None
        if not paused_this_session:
            collector = threading.Thread(
                target=_collect_availability,
                args=(collector_stop, runtime_root, evidence_root, credentials,
                      modules, start, end), daemon=True, name="qie-availability-collector")
            collector.start()
        _write(path, "STREAM_ACTIVE", now)
        heartbeat_stop = threading.Event()

        def heartbeat():
            while not heartbeat_stop.wait(60):
                _write(path, "STREAM_ACTIVE", datetime.datetime.now(UTC))

        heartbeat_thread = threading.Thread(target=heartbeat, daemon=True,
                                            name="qie-stream-heartbeat")
        heartbeat_thread.start()
        try:
            with modules["process_lock"].ProcessLock(
                    os.path.join(runtime_root, "qie-stream.lock")):
                modules["stream_service"].run(
                    credentials, SYMBOLS, runtime_root,
                    min(86400, max(1, (end - now).total_seconds())), modules,
                    start, end, external_stop=stop)
        except Exception as exc:
            _write(path, "STREAM_RETRY", datetime.datetime.now(UTC),
                   exc.__class__.__name__)
        finally:
            heartbeat_stop.set()
            heartbeat_thread.join(timeout=3)
            collector_stop.set()
            if collector is not None:
                collector.join(timeout=3)
        stop.wait(60)
