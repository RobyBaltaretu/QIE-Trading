#!/usr/bin/env python3
"""E09 fault injection and negative tests for QIE paper (no network, fakes only).

Run:  python3 -I docs/audit/multidisciplinary/scripts/E09_fault_injection.py
Writes JSON results to /tmp/qie-audit-E09/fault_injection.json.
Every sender is a local fake; nothing contacts Alpaca. Temporary SQLite files
live under /tmp/qie-audit-E09/. Production code is imported, never modified.
"""

import base64
import datetime
import http.client
import importlib.util
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
WORK = "/tmp/qie-audit-E09"
os.makedirs(WORK, exist_ok=True)
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)
PERMIT_KEY = b"QIE-E09-test-only-owner-permit-key-32-bytes"
RESULTS = []


def load(folder, name):
    path = os.path.join(ROOT, folder, name + ".py")
    spec = importlib.util.spec_from_file_location("e09_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


config = load("qie-paper", "config")
client = load("qie-paper", "alpaca_client")
oms = load("qie-paper", "oms")
execution = load("qie-paper", "execution")
preflight = load("qie-paper", "preflight")
reservations = load("qie-paper", "reservations")
risk_ledger = load("qie-paper", "risk_ledger")
process_lock = load("qie-paper", "process_lock")
secret_store = load("qie-paper", "secret_store")
operator_access = load("qie-paper", "operator_access")
dashboard = load("qie-paper", "dashboard")
snapshots = load("qie-paper", "snapshots")
recovery = load("qie-paper", "recovery")
observability = load("qie-paper", "observability")
trade_updates = load("qie-paper", "trade_updates")


def record(test_id, title, expected, observed, verdict, detail=""):
    RESULTS.append({"id": test_id, "title": title, "expected": expected,
                    "observed": observed, "verdict": verdict, "detail": detail})
    print("[%s] %-6s %s :: %s" % (test_id, verdict, title, observed))


def tmpdir(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def release(rec_hash="a" * 64, reservation_id="reservation", minutes=5, risk=80, notional=4000):
    return oms.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", rec_hash, "ORB_LONG_V1", "TEST", "LONG",
        NOW, NOW + datetime.timedelta(minutes=minutes), "40", "39.4", "41.2", "1",
        risk, notional, "b" * 64, "c" * 64, reservation_id, "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
    )


def permit(item, at=NOW, ttl=300):
    return oms.create_owner_permit(
        item, "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12],
        at, PERMIT_KEY, ttl_seconds=ttl)


def ready_report(item, at=NOW):
    return preflight.attest(preflight.PreflightInput(
        item.recommendation_hash, "READY_FOR_OWNER_PAPER_APPROVAL", "TEST", item.expires_at,
        "40", True, True,
        preflight.AccountSnapshot("paper-api.alpaca.markets", "ACTIVE", False, False, False,
                                  "100000", at, "1" * 64),
        preflight.AssetSnapshot("TEST", True, True, True, "us_equity", at, "2" * 64),
        preflight.ClockSnapshot(True, at, at + datetime.timedelta(hours=1), "3" * 64),
        preflight.DataHealth("IEX", True, 0, at, 5, "4" * 64),
        preflight.LocalBrokerState(0, 0, 0, 0, True, False), quantity=item.quantity,
    ), at, False, item, tuple(ch * 64 for ch in "12345"), PERMIT_KEY)


CREDS = config.Credentials("PKFAKEFAKEFAKE", "fake-secret-value-never-real")
EXEC_CONFIG = config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True)


def submit_with(sender, name):
    folder = tmpdir(name)
    connection = oms.connect(os.path.join(folder, "oms.sqlite3"))
    item = release()
    try:
        state = execution.submit_once(
            item, permit(item), ready_report(item), EXEC_CONFIG, CREDS, oms, client, preflight,
            lambda r, i, n: True, lambda n: True, connection, sender, NOW, PERMIT_KEY)
        outcome = ("returned", state.status.value)
    except Exception as exc:  # noqa: BLE001 - we record the class
        outcome = ("raised", type(exc).__name__)
    states = [s.status.value for s in oms.list_states(connection)]
    connection.close()
    return outcome, states


# ---------------------------------------------------------------- FI-01 live endpoint
def fi01_live_endpoint():
    variants = [
        "https://api.alpaca.markets", "http://paper-api.alpaca.markets",
        "https://paper-api.alpaca.markets@api.alpaca.markets",
        "https://PAPER-API.ALPACA.MARKETS", "https://paper-api.alpaca.markets.",
        "https://paper-api.alpaca.markets:443", "https://paper-api.alpaca.markets/v2",
        "https://paper-api.alpaca.markets.evil.test",
    ]
    accepted_validate, accepted_execute = [], []
    sent = []
    fake = lambda m, u, h, b, t: sent.append(u) or client.HttpResponse(200, b"{}", {})
    for url in variants:
        cfg = config.DEFAULT_CONFIG._replace(trading_base_url=url, mode="PAPER",
                                             network_enabled=True, owner_paper_authorized=True)
        try:
            config.validate_config(cfg, for_execution=True)
            accepted_validate.append(url)
        except config.PaperConfigError:
            pass
        try:
            client.execute(cfg, CREDS, client.account_request(), fake)
            accepted_execute.append(url)
        except client.AlpacaClientError:
            pass
    # duck-typed config object that claims live_trading_forbidden but points live
    class Duck:
        trading_base_url = "https://api.alpaca.markets"
        network_enabled = True
        live_trading_forbidden = True
        mode = "PAPER"
        owner_paper_authorized = True
    try:
        client.execute(Duck(), CREDS, client.account_request(), fake)
        accepted_execute.append("duck-live")
    except client.AlpacaClientError:
        pass
    # live_trading_forbidden=False is refused
    try:
        config.validate_config(config.DEFAULT_CONFIG._replace(live_trading_forbidden=False))
        lf = "accepted"
    except config.PaperConfigError:
        lf = "refused"
    # environment variables cannot change the endpoint: config reads none
    env_reads = [line for line in open(os.path.join(ROOT, "qie-paper", "config.py"), encoding="utf-8")
                 if "os.environ" in line or "getenv" in line]
    # an uppercase spelling of the same paper host is not a live risk
    real = [u for u in accepted_validate if u.lower() != "https://paper-api.alpaca.markets"]
    ok = not real and not accepted_execute and lf == "refused" and not sent and not env_reads
    record("FI-01", "Variantes de endpoint live/paper", "todas rechazadas, 0 envíos",
           "validate acepta=%s execute acepta=%s live_forbidden=False->%s envíos=%d lecturas_env=%d"
           % (accepted_validate, accepted_execute, lf, len(sent), len(env_reads)),
           "PASS" if ok else "FAIL")


# ---------------------------------------------------------------- FI-02..06 submit faults
def fi02_submit_faults():
    cases = {
        "HTTP_500_json": lambda m, u, h, b, t: client.HttpResponse(500, b'{"message":"x"}', {}),
        "HTTP_502_html": lambda m, u, h, b, t: client.HttpResponse(502, b"<html>Bad gateway</html>", {}),
        "HTTP_504_empty": lambda m, u, h, b, t: client.HttpResponse(504, b"", {}),
        "HTTP_429": lambda m, u, h, b, t: client.HttpResponse(429, b'{"message":"rate limit"}', {}),
        "HTTP_422": lambda m, u, h, b, t: client.HttpResponse(422, b'{"code":40010001}', {}),
        "socket_timeout": lambda m, u, h, b, t: (_ for _ in ()).throw(socket.timeout("read")),
        "URLError_timeout": lambda m, u, h, b, t: (_ for _ in ()).throw(
            urllib.error.URLError(socket.timeout("connect"))),
        "RemoteDisconnected": lambda m, u, h, b, t: (_ for _ in ()).throw(
            http.client.RemoteDisconnected("closed")),
        "IncompleteRead": lambda m, u, h, b, t: (_ for _ in ()).throw(http.client.IncompleteRead(b"")),
        "200_non_json": lambda m, u, h, b, t: client.HttpResponse(200, b"OK", {}),
        "200_wrong_client_id": lambda m, u, h, b, t: client.HttpResponse(
            200, json.dumps({"id": "x1", "status": "new", "client_order_id": "qie-other"}).encode(), {}),
    }
    table = {}
    for name, sender in cases.items():
        table[name] = submit_with(sender, "fi02_" + name)
    # ambiguous responses that leave SUBMITTING without being marked unknown
    silent = [k for k, (outcome, states) in table.items()
              if states == ["SUBMITTING"]]
    record("FI-02", "Fallos HTTP/transporte durante POST /v2/orders",
           "toda respuesta ambigua (5xx, cuerpo no JSON, URLError, IncompleteRead) -> SUBMISSION_UNKNOWN",
           json.dumps({k: [v[0], v[1], s] for k, (v, s) in table.items()}),
           "FAIL" if silent else "PASS",
           "quedan en SUBMITTING sin marca de desconocido: %s" % silent)
    return silent


def fi03_dashboard_counts_submitting():
    runtime = load("qie-paper", "runtime")
    folder = tmpdir("fi03")
    connection = oms.connect(os.path.join(folder, "oms.sqlite3"))
    item = release()
    try:
        execution.submit_once(item, permit(item), ready_report(item), EXEC_CONFIG, CREDS, oms, client,
                              preflight, lambda r, i, n: True, lambda n: True, connection,
                              lambda m, u, h, b, t: client.HttpResponse(503, b"", {}), NOW, PERMIT_KEY)
    except Exception:
        pass
    risk = risk_ledger.connect(os.path.join(folder, "risk.sqlite3"))
    audit = observability.connect(os.path.join(folder, "audit.sqlite3"))
    performance = load("qie-paper", "performance")
    perf = performance.connect(os.path.join(folder, "performance.sqlite3"))
    res = reservations.connect(os.path.join(folder, "res.sqlite3"))
    rt = runtime.RuntimeConnections(folder, connection, res, risk, audit, perf)
    flags = {k: True for k in runtime.EXTERNAL_FLAGS}
    view = runtime.dashboard_state(rt, flags, NOW, oms, risk_ledger, observability, performance)
    record("FI-03", "Intent en SUBMITTING (tras 503) y estado del panel",
           "readiness BLOCKED por envío no resuelto",
           "readiness=%s blockers=%s unknown_count=%s" % (
               view["readiness"], view["blockers"], view["oms"]["unknown_submission_count"]),
           "PASS" if view["readiness"] == "BLOCKED" else "FAIL",
           "dashboard_state solo cuenta SUBMISSION_UNKNOWN; SUBMITTING no bloquea")
    runtime.close_runtime(rt)


# ---------------------------------------------------------------- FI-04 recovery 404 / stuck
def fi04_recovery():
    folder = tmpdir("fi04")
    connection = oms.connect(os.path.join(folder, "oms.sqlite3"))
    for idx, rh in enumerate(("a" * 64, "d" * 64)):
        item = release(rec_hash=rh)
        try:
            execution.submit_once(item, permit(item), ready_report(item), EXEC_CONFIG, CREDS, oms,
                                  client, preflight, lambda r, i, n: True, lambda n: True, connection,
                                  lambda m, u, h, b, t: (_ for _ in ()).throw(socket.timeout()), NOW, PERMIT_KEY)
        except Exception:
            pass
    modules = {"oms": oms, "execution": execution, "alpaca_client": client,
               "bracket_reconciliation": load("qie-paper", "bracket_reconciliation")}
    calls = []
    def sender(m, u, h, b, t):
        calls.append((m, u))
        return client.HttpResponse(404, b'{"message":"order not found"}', {})
    try:
        recovery.reconcile_all(connection, config.research_network_config(True), CREDS, sender, NOW,
                               modules)
        out = "completed"
    except Exception as exc:
        out = "raised %s" % type(exc).__name__
    states = [s.status.value for s in oms.list_states(connection)]
    record("FI-04", "Recuperación tras reinicio con 404 en by_client_order_id",
           "cada intent se resuelve o se informa individualmente; nunca se libera riesgo",
           "%s; llamadas=%d; estados=%s" % (out, len(calls), states),
           "PASS (fail-closed) / disponibilidad degradada" if states.count("SUBMISSION_UNKNOWN") == 2
           else "FAIL",
           "reconcile_all aborta en el primer intent; el segundo no se consulta")
    connection.close()


# ---------------------------------------------------------------- FI-05 permits
def fi05_permits():
    folder = tmpdir("fi05")
    item = release()
    obs = {}
    # 1) a permit signed with public data but not the operator key must fail.
    forged = oms.create_owner_permit(
        item,
        "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW,
        b"wrong-E09-owner-permit-key-32-bytes",
    )
    try:
        oms.build_intent(item, forged, NOW, PERMIT_KEY)
        obs["forged_from_public_hash_accepted"] = True
    except oms.OmsError:
        obs["forged_from_public_hash_accepted"] = False
    # 2) expired
    try:
        oms.build_intent(item, permit(item, at=NOW - datetime.timedelta(seconds=400)), NOW, PERMIT_KEY)
        obs["expired"] = "accepted"
    except oms.OmsError:
        obs["expired"] = "refused"
    # 3) approved in the future (clock skew)
    try:
        oms.build_intent(item, permit(item, at=NOW + datetime.timedelta(seconds=30)), NOW, PERMIT_KEY)
        obs["future_approval"] = "accepted"
    except oms.OmsError:
        obs["future_approval"] = "refused"
    # 4) permit for other recommendation
    try:
        oms.build_intent(release(rec_hash="e" * 64), permit(item), NOW, PERMIT_KEY)
        obs["cross_recommendation"] = "accepted"
    except oms.OmsError:
        obs["cross_recommendation"] = "refused"
    # 5) tampered expiry
    try:
        oms.build_intent(item, permit(item)._replace(expires_at=NOW + datetime.timedelta(hours=5)), NOW, PERMIT_KEY)
        obs["tampered_expiry"] = "accepted"
    except oms.OmsError:
        obs["tampered_expiry"] = "refused"
    try:
        oms.build_intent(item._replace(symbol="OTHER"), permit(item), NOW, PERMIT_KEY)
        obs["same_hash_changed_symbol"] = "accepted"
    except oms.OmsError:
        obs["same_hash_changed_symbol"] = "refused"
    # 6) reuse same permit twice, same OMS
    conn = oms.connect(os.path.join(folder, "oms.sqlite3"))
    sends = []
    ack = lambda m, u, h, b, t: sends.append(u) or client.HttpResponse(200, json.dumps({
        "id": "broker-%d" % len(sends), "status": "new",
        "client_order_id": json.loads(b)["client_order_id"]}).encode(), {})
    signed = permit(item)
    execution.submit_once(item, signed, ready_report(item), EXEC_CONFIG, CREDS, oms, client, preflight,
                          lambda r, i, n: True, lambda n: True, conn, ack, NOW, PERMIT_KEY)
    try:
        execution.submit_once(item, signed, ready_report(item), EXEC_CONFIG, CREDS, oms, client,
                              preflight, lambda r, i, n: True, lambda n: True, conn, ack, NOW, PERMIT_KEY)
        obs["reuse_same_oms"] = "accepted"
    except Exception as exc:
        obs["reuse_same_oms"] = "refused:%s" % type(exc).__name__
    conn.close()
    # 7) reuse after OMS loss with the real reservation ledger (BOUND is idempotent)
    resdb = reservations.connect(os.path.join(folder, "res.sqlite3"))
    rid = reservations.derive_reservation_id("rec", "c" * 64)
    item2 = release(reservation_id=rid)
    reservations.reserve(resdb, rid, item2.recommendation_hash, "c" * 64, 80, 4000, NOW,
                         item2.expires_at)
    permit2 = permit(item2)
    validator = lambda r, i, n: reservations.validate_and_bind(resdb, r, i, n, permit2)
    first_oms = oms.connect(os.path.join(folder, "oms_a.sqlite3"))
    execution.submit_once(item2, permit2, ready_report(item2), EXEC_CONFIG, CREDS, oms, client,
                          preflight, validator, lambda n: True, first_oms, ack, NOW, PERMIT_KEY)
    first_oms.close()
    os.unlink(os.path.join(folder, "oms_a.sqlite3"))  # simulated OMS loss/corruption
    second_oms = oms.connect(os.path.join(folder, "oms_b.sqlite3"))
    try:
        st = execution.submit_once(item2, permit2, ready_report(item2), EXEC_CONFIG, CREDS, oms,
                                   client, preflight, validator, lambda n: True, second_oms, ack, NOW, PERMIT_KEY)
        obs["reuse_after_oms_loss"] = "accepted -> second POST (%s)" % st.status.value
    except Exception as exc:
        obs["reuse_after_oms_loss"] = "refused:%s" % type(exc).__name__
    second_oms.close()
    obs["total_posts"] = len(sends)
    weak = (obs["forged_from_public_hash_accepted"] or len(sends) != 2 or any(
        not obs[k].startswith("refused") for k in ("expired", "future_approval",
            "cross_recommendation", "tampered_expiry", "same_hash_changed_symbol",
            "reuse_same_oms", "reuse_after_oms_loss")))
    record("FI-05", "Permisos del propietario: falsificación, caducidad, reutilización",
           "permiso ligado a un factor humano/secreto, de un solo uso y no reutilizable",
           json.dumps(obs), "FAIL" if weak else "PASS",
           "HMAC de prueba y nonce durable fuera del OMS; un BOUND firmado no permite un 2.º POST "
           "si se pierde oms.sqlite3 (solo el client_order_id único de Alpaca lo frenaría)")


# ---------------------------------------------------------------- FI-06 forged preflight
def fi06_forged_preflight():
    item = release()
    projection = {"schema_version": preflight.PREFLIGHT_SCHEMA,
                  "recommendation_hash": item.recommendation_hash, "evaluated_at": NOW,
                  "status": preflight.PreflightStatus.READY,
                  "reasons": ("ALL_PAPER_PREFLIGHT_CHECKS_PASSED",), "preview_only": False}
    forged = preflight.PreflightReport(*projection.values(), preflight._hash(projection))
    try:
        preflight.validate_report(forged, item, PERMIT_KEY)
        verdict = "accepted"
    except preflight.PreflightError:
        verdict = "refused"
    record("FI-06", "Informe de preflight READY fabricado sin consultar al broker",
           "rechazado (MAC o vínculo con respuestas del broker)",
           "validate_report -> %s" % verdict, "FAIL" if verdict == "accepted" else "PASS",
           "SHA-256 publico sin la firma HMAC del colector")


# ---------------------------------------------------------------- FI-07 reservations
def fi07_reservations():
    folder = tmpdir("fi07")
    path = os.path.join(folder, "res.sqlite3")
    conn = reservations.connect(path)
    obs = {}
    rid = lambda n: reservations.derive_reservation_id("rec-%d" % n, ("%x" % n) * 64 if n < 16 else "f" * 64)
    # bound reservation expires while the position may still be open
    reservations.reserve(conn, rid(1), "1" * 64, "1" * 64, 100, 4000, NOW, NOW + datetime.timedelta(minutes=5))
    reservations.bind_intent(conn, rid(1), "9" * 64, NOW)
    later = NOW + datetime.timedelta(minutes=6)
    accepted = 0
    for n in (2, 3, 4):
        try:
            reservations.reserve(conn, rid(n), ("%x" % n) * 64, ("%x" % n) * 64, 100, 4000, later,
                                 later + datetime.timedelta(minutes=5))
            accepted += 1
        except reservations.PaperReservationError:
            pass
    total = conn.execute("SELECT SUM(risk_minor) FROM paper_risk_reservations WHERE status IN ('ACTIVE','BOUND')").fetchone()[0]
    obs["risk_minor_reserved_ACTIVE_or_BOUND"] = total
    obs["accepted_after_expiry"] = accepted
    conn.close()
    # concurrent reservations (two connections, threads)
    path2 = os.path.join(folder, "race.sqlite3")
    reservations.connect(path2).close()
    barrier = threading.Barrier(4)
    outcomes = []
    def worker(n):
        c = reservations.connect(path2)
        barrier.wait()
        try:
            reservations.reserve(c, rid(n), ("%x" % n) * 64, ("%x" % n) * 64, 90, 4000, NOW,
                                 NOW + datetime.timedelta(minutes=5))
            outcomes.append("ok")
        except Exception as exc:
            outcomes.append(type(exc).__name__)
        c.close()
    threads = [threading.Thread(target=worker, args=(n,)) for n in (5, 6, 7, 8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    obs["concurrent_4x90_limit_200"] = sorted(outcomes)
    leak = total > 200
    race_ok = outcomes.count("ok") <= 2
    record("FI-07", "Reservas: caducidad de BOUND y carrera concurrente",
           "riesgo reservado nunca > 200 céntimos mientras la orden puede seguir viva; carrera serializada",
           json.dumps(obs), ("FAIL" if leak else "PASS") + ("/race-PASS" if race_ok else "/race-FAIL"),
           "el agregado ignora BOUND con expires_at vencido; mitigado por preflight (0 posiciones/órdenes)")


# ---------------------------------------------------------------- FI-08 storage tampering
def fi08_storage():
    folder = tmpdir("fi08")
    path = os.path.join(folder, "risk.sqlite3")
    def enrolled(name):
        db = risk_ledger.connect(os.path.join(folder, name + ".sqlite3"))
        anchor = risk_ledger.RiskAnchor(os.path.join(folder, name + ".head"), b"t" * 32)
        risk_ledger.bind_anchor(db, anchor, initialize=True)
        return db

    def detected(db):
        try:
            risk_ledger.verify(db)
        except risk_ledger.RiskLedgerError:
            return True
        return False

    conn = enrolled("kill")
    risk_ledger.activate_kill_switch(conn, "operator emergency", NOW)
    obs = {"kill_switch_before": risk_ledger.state(conn, NOW).kill_switch}
    conn.execute("DELETE FROM paper_risk_events WHERE sequence=(SELECT MAX(sequence) FROM paper_risk_events)")
    obs["tail_delete_detected"] = detected(conn)
    conn.close()
    conn = enrolled("settlement")
    risk_ledger.record_settlement(conn, "a" * 64, "2026-12-01", -250, NOW)
    row = conn.execute("SELECT sequence,event_type,entity_id,occurred_at,payload_json,previous_hash FROM paper_risk_events").fetchone()
    payload = json.loads(row[4])
    key = [k for k in payload if "pnl" in k][0]
    payload[key] = 0
    pj = risk_ledger._canonical(payload)
    newhash = risk_ledger._hash({"event_type": row[1], "entity_id": row[2], "occurred_at": row[3],
                                 "payload_json": pj, "previous_hash": row[5]})
    conn.execute("UPDATE paper_risk_events SET payload_json=?, event_hash=? WHERE sequence=?", (pj, newhash, row[0]))
    obs["coherent_rewrite_detected"] = detected(conn)
    conn.close()
    conn = enrolled("naive")
    risk_ledger.record_settlement(conn, "a" * 64, "2026-12-01", -250, NOW)
    conn.execute("UPDATE paper_risk_events SET payload_json=replace(payload_json,'0','1')")
    try:
        risk_ledger.state(conn, NOW)
        obs["naive_edit"] = "undetected"
    except risk_ledger.RiskLedgerError:
        obs["naive_edit"] = "detected"
    conn.close()
    # 4) byte corruption of the SQLite file
    p2 = os.path.join(folder, "oms.sqlite3")
    c = oms.connect(p2)
    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    c.close()
    data = bytearray(open(p2, "rb").read())
    for i in range(100, 400):
        data[i] = 0xFF
    open(p2, "wb").write(bytes(data))
    try:
        c = oms.connect(p2)
        oms.list_states(c)
        obs["byte_corruption"] = "opened silently"
    except sqlite3.DatabaseError as exc:
        obs["byte_corruption"] = "DatabaseError: %s" % str(exc)[:40]
    tamper = not (obs["kill_switch_before"] and obs["tail_delete_detected"]
                  and obs["coherent_rewrite_detected"] and obs["naive_edit"] == "detected"
                  and obs["byte_corruption"].startswith("DatabaseError"))
    record("FI-08", "Manipulación/corrupción de SQLite (risk ledger, OMS)",
           "borrado de cola o reescritura coherente detectados",
           json.dumps(obs), "FAIL (sin anclaje/HMAC)" if tamper else "PASS",
           "riesgo con cabeza HMAC externa, OMS solo prueba de corrupcion binaria")


# ---------------------------------------------------------------- FI-09 clock skew on kill switch
def fi09_clock_skew():
    folder = tmpdir("fi09")
    conn = risk_ledger.connect(os.path.join(folder, "risk.sqlite3"))
    skewed = NOW + datetime.timedelta(hours=1)  # clock ahead when the operator pressed the switch
    risk_ledger.activate_kill_switch(conn, "emergency with clock ahead", skewed)
    st = risk_ledger.state(conn, NOW + datetime.timedelta(minutes=10))  # clock corrected
    conn.close()
    # stale-but-consistent "now" accepted by submit_once
    item = release()
    stale = ready_report(item, at=NOW)
    conn2 = oms.connect(os.path.join(folder, "oms.sqlite3"))
    sends = []
    try:
        execution.submit_once(item, permit(item), stale, EXEC_CONFIG, CREDS, oms, client, preflight,
                              lambda r, i, n: True, lambda n: True, conn2,
                              lambda m, u, h, b, t: sends.append(1) or client.HttpResponse(
                                  200, json.dumps({"id": "b", "status": "new",
                                                   "client_order_id": json.loads(b)["client_order_id"]}).encode(), {}),
                              NOW + datetime.timedelta(seconds=5), PERMIT_KEY)
    except Exception:
        pass
    conn2.close()
    record("FI-09", "Desfase horario: kill switch registrado con reloj adelantado",
           "kill switch efectivo inmediatamente con independencia del reloj",
           "kill_switch=%s execution_allowed=%s; submit con now inyectado aceptó %d POST "
           "(frescura relativa al reloj del llamador)" % (st.kill_switch, st.execution_allowed, len(sends)),
           "FAIL" if not st.kill_switch else "PASS",
           "risk_ledger.state ignora eventos con occurred_at > as_of")


# ---------------------------------------------------------------- FI-10 process lock
def fi10_process_lock():
    folder = tmpdir("fi10")
    path = os.path.join(folder, "qie.lock")
    with open(path, "w") as fh:
        json.dump({"pid": 999999}, fh)  # stale PID
    barrier = threading.Barrier(2)
    holders = []

    def run(name):
        lock = process_lock.ProcessLock(path)
        try:
            barrier.wait()
            lock.acquire()
            try:
                holders.append(name)
                time.sleep(0.2)
            finally:
                lock.release()
        except process_lock.ProcessLockError as exc:
            holders.append("%s:%s" % (name, exc))
    a = threading.Thread(target=run, args=("A",), name="A")
    b = threading.Thread(target=run, args=("B",), name="B")
    a.start(); b.start(); a.join(); b.join()
    both = holders.count("A") + holders.count("B") == 2
    record("FI-10", "TOCTOU en limpieza de lock obsoleto (dos contendientes)",
           "solo un proceso adquiere el lock",
           "adquirieron=%s" % holders, "FAIL" if both else "PASS",
           "se compite por un descriptor del mismo inode; release() no borra el fichero")


# ---------------------------------------------------------------- FI-11 kill switch vs dashboard lock
def fi11_kill_switch_locked():
    folder = tmpdir("fi11")
    runtime_root = os.path.join(folder, "runtime")
    os.makedirs(runtime_root)
    cli = load("qie-paper", "operator_cli")
    modules = cli._modules()
    modules["runtime"].default_root = lambda: os.path.realpath(runtime_root)
    cli._modules = lambda: modules
    holder = process_lock.ProcessLock(os.path.join(runtime_root, "qie-paper.lock")).acquire()
    try:
        try:
            code = cli.main(["--runtime-root", os.path.realpath(runtime_root), "--secret-path",
                             os.path.join(folder, "none.dpapi"), "kill-switch", "--reason", "test"])
            out = "exit %s" % code
        except Exception as exc:
            out = "raised %s: %s" % (type(exc).__name__, exc)
    finally:
        holder.release()
    conn = risk_ledger.connect(os.path.join(runtime_root, "risk.sqlite3"))
    ks = risk_ledger.state(conn, datetime.datetime.now(UTC)).kill_switch
    conn.close()
    record("FI-11", "Kill switch mientras el dashboard mantiene qie-paper.lock",
           "el kill switch se activa siempre", "%s; kill_switch=%s" % (out, ks),
           "FAIL" if not ks else "PASS",
           "operator_cli dashboard retiene el mismo lock durante toda su vida (autoarranque al iniciar sesión)")


# ---------------------------------------------------------------- FI-12 dashboard exposure
def fi12_dashboard():
    server = dashboard.create_server(lambda: {"mode": "RESEARCH_ONLY", "risk": {"equity_minor": 20000}},
                                     port=0, private_provider=lambda: {"x": 1},
                                     private_auth=lambda c: c == "correct-token-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
                                     audit_provider=lambda before: {"events": []})
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    obs = {}
    basic = "Basic " + base64.b64encode(
        b"qie:correct-token-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx").decode("ascii")
    def get(path, headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", path, headers=headers)
        r = c.getresponse()
        body = r.read()
        hdrs = dict(r.getheaders())
        c.close()
        return r.status, body, hdrs
    s, body, h = get("/api/status", {"Host": "attacker.example:8765", "Origin": "http://attacker.example"})
    obs["foreign_host_status"] = s
    obs["acao"] = h.get("Access-Control-Allow-Origin")
    obs["foreign_host_cf_like"] = get("/api/status", {"Host": "qie.public-domain.example",
                                                        "CF-Connecting-IP": "203.0.113.9"})[0]
    obs["private_no_token"] = get("/api/private/account", {})[0]
    obs["status_no_token"] = get("/api/status", {})[0]
    obs["private_wrong_token"] = get("/api/private/account", {
        "Authorization": basic, "X-QIE-Operator-Token": "a" * 43})[0]
    obs["private_ok_token"] = get("/api/private/account", {
        "Authorization": basic, "X-QIE-Operator-Token": "correct-token-" + "x" * 32})[0]
    obs["post"] = None
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("POST", "/api/status", body=b"{}")
    obs["post"] = c.getresponse().status
    c.close()
    obs["traversal"] = get("/app/assets/index-..%2f..%2fconfig.py", {"Authorization": basic})[0]
    obs["audit_bad"] = get("/api/audit?before=-1&x=1", {"Authorization": basic})[0]
    try:
        dashboard.create_server(lambda: {}, host="0.0.0.0", port=0)
        obs["bind_0000"] = "accepted"
    except ValueError:
        obs["bind_0000"] = "refused"
    server.shutdown()
    server.server_close()
    exposed = (obs["foreign_host_status"] != 421 or obs["status_no_token"] != 401
               or obs["private_ok_token"] != 200)
    record("FI-12", "Panel HTTP: Host ajeno (DNS rebinding / túnel), token, métodos",
           "Host no permitido -> 421/403; endpoints sensibles autenticados",
           json.dumps(obs), "FAIL" if exposed else "PASS",
           "no hay validación de Host; con cloudflared delante, 'solo loopback' no limita el alcance")


# ---------------------------------------------------------------- FI-13 secret store on Linux
def fi13_secret_store():
    folder = tmpdir("fi13")
    obs = {}
    try:
        secret_store.save(os.path.join(folder, "s.dpapi"), "PKX", "Y")
        obs["save_default"] = "saved"
    except secret_store.SecretStoreError as exc:
        obs["save_default"] = "refused: %s" % exc
    obs["files_after"] = os.listdir(folder)
    try:
        operator_access.ensure(os.path.join(folder, "op.dpapi"), secret_store)
        obs["operator_access_ensure"] = "created"
    except Exception as exc:
        obs["operator_access_ensure"] = "%s: %s" % (type(exc).__name__, exc)
    obs["verify_without_store"] = operator_access.verify(os.path.join(folder, "op.dpapi"), secret_store, "x" * 43)
    # malformed decrypted payloads
    path = os.path.join(folder, "bad.dpapi")
    open(path, "wb").write(b"blob")
    for label, payload in (("list", b"[1]"), ("int", b"5"), ("live_host", json.dumps({
            "schema_version": secret_store.SCHEMA, "key_id": "AK", "secret_key": "s",
            "trading_host": "api.alpaca.markets"}).encode())):
        try:
            secret_store.load(path, config.Credentials, unprotect=lambda d, p=payload: p)
            obs["load_" + label] = "accepted"
        except secret_store.SecretStoreError:
            obs["load_" + label] = "SecretStoreError"
        except Exception as exc:
            obs["load_" + label] = "uncaught %s" % type(exc).__name__
    # A paper host alone does not establish a paper credential.
    good = json.dumps({"schema_version": secret_store.SCHEMA, "key_id": "AKLIVEKEY",
                       "secret_key": "s", "trading_host": "paper-api.alpaca.markets"}).encode()
    try:
        secret_store.load(path, config.Credentials, unprotect=lambda d: good)
        obs["live_prefix_key_accepted"] = True
    except secret_store.SecretStoreError:
        obs["live_prefix_key_accepted"] = False
    # repr / str of credentials must not leak
    obs["repr_leak"] = "fake-secret" in repr(CREDS) or "fake-secret" in str(CREDS)
    try:
        client.execute(EXEC_CONFIG, CREDS, client.account_request(),
                       lambda m, u, h, b, t: client.HttpResponse(401, b'{"message":"unauthorized"}', {}))
    except Exception as exc:
        obs["401_message_leak"] = "fake-secret" in str(exc)
        obs["401_class"] = type(exc).__name__
    if os.name == "nt":
        def pair(key_id, secret):
            return key_id == "PKX" and secret == "Y"
        platform_ok = (obs["save_default"] == "saved"
                       and secret_store.load(os.path.join(folder, "s.dpapi"), pair)
                       and obs["operator_access_ensure"] == "created")
    else:
        platform_ok = obs["save_default"].startswith("refused") and not obs["files_after"]
    ok = (platform_ok and not obs["repr_leak"] and obs.get("401_message_leak") is False
          and not obs["live_prefix_key_accepted"] and not obs["verify_without_store"]
          and all(obs["load_" + name] == "SecretStoreError" for name in ("int", "list", "live_host")))
    record("FI-13", "DPAPI, malformed payloads, credential validation and redaction",
           "fail-closed sin persistir secretos en claro; errores controlados",
           json.dumps(obs), "PASS" if ok else "FAIL")


# ---------------------------------------------------------------- FI-14 stale data / WS loss / local!=broker
def fi14_preflight_negative():
    item = release()
    base = dict(
        account=preflight.AccountSnapshot("paper-api.alpaca.markets", "ACTIVE", False, False, False, "100000", NOW, "1" * 64),
        asset=preflight.AssetSnapshot("TEST", True, True, True, "us_equity", NOW, "2" * 64),
        clock=preflight.ClockSnapshot(True, NOW, NOW + datetime.timedelta(hours=1), "3" * 64),
        data=preflight.DataHealth("IEX", True, 0, NOW, 5, "4" * 64),
        broker=preflight.LocalBrokerState(0, 0, 0, 0, True, False))
    def run(**over):
        b = dict(base); b.update(over)
        return preflight.evaluate_preflight(preflight.PreflightInput(
            item.recommendation_hash, "READY_FOR_OWNER_PAPER_APPROVAL", "TEST", item.expires_at, "40",
            True, True, b["account"], b["asset"], b["clock"], b["data"], b["broker"], quantity="1"), NOW)
    inv = snapshots.parse_inventory([], [{"symbol": "TEST", "qty": "1"}], ())
    cases = {
        "ws_disconnected": run(data=base["data"]._replace(stream_connected=False)),
        "data_stale_60s": run(data=base["data"]._replace(last_event_at=NOW - datetime.timedelta(seconds=60))),
        "gap_open": run(data=base["data"]._replace(gaps_open=1)),
        "clock_snapshot_11s": run(clock=base["clock"]._replace(captured_at=NOW - datetime.timedelta(seconds=11))),
        "future_snapshot": run(account=base["account"]._replace(captured_at=NOW + datetime.timedelta(seconds=5))),
        "broker_position_unknown_locally": run(broker=preflight.LocalBrokerState(
            0, inv.open_order_count, 0, inv.broker_position_count, inv.positions_match, False)),
        "unresolved_submission": run(broker=base["broker"]._replace(unresolved_submission_count=1)),
        "live_host_account": run(account=base["account"]._replace(endpoint_host="api.alpaca.markets")),
    }
    table = {k: (v.status.value, list(v.reasons)) for k, v in cases.items()}
    bad = [k for k, v in table.items() if v[0] == "READY"]
    record("FI-14", "Preflight con datos obsoletos, WS caído, estado local≠broker",
           "NOT_READY en todos", json.dumps(table), "FAIL" if bad else "PASS")


# ---------------------------------------------------------------- FI-15 duplicated / out-of-order events
def fi15_events():
    folder = tmpdir("fi15")
    conn = oms.connect(os.path.join(folder, "oms.sqlite3"))
    item = release()
    state = execution.submit_once(item, permit(item), ready_report(item), EXEC_CONFIG, CREDS, oms, client,
                                  preflight, lambda r, i, n: True, lambda n: True, conn,
                                  lambda m, u, h, b, t: client.HttpResponse(200, json.dumps({
                                      "id": "broker-1", "status": "new",
                                      "client_order_id": json.loads(b)["client_order_id"]}).encode(), {}), NOW, PERMIT_KEY)
    cid = state.intent.client_order_id
    def msg(event, status, exec_id=None, qty=None, ts="2026-12-01T15:00:05Z"):
        data = {"event": event, "timestamp": ts,
                "order": {"id": "broker-1", "client_order_id": cid, "status": status}}
        if exec_id:
            data.update({"execution_id": exec_id, "qty": qty, "price": "40"})
        return json.dumps({"stream": "trade_updates", "data": data})
    obs = {}
    trade_updates.apply(conn, trade_updates.parse(msg("fill", "filled", "ex-1", "1")), oms)
    try:
        trade_updates.apply(conn, trade_updates.parse(msg("fill", "filled", "ex-1", "1")), oms)
        obs["duplicate_fill"] = "accepted"
    except Exception as exc:
        obs["duplicate_fill"] = "refused:%s" % type(exc).__name__
    try:
        trade_updates.apply(conn, trade_updates.parse(msg("fill", "filled", "ex-2", "5")), oms)
        obs["overfill_qty5_on_qty1"] = "accepted"
    except Exception as exc:
        obs["overfill_qty5_on_qty1"] = "refused:%s" % type(exc).__name__
    try:
        trade_updates.apply(conn, trade_updates.parse(msg("canceled", "canceled", ts="2026-12-01T14:59:00Z")), oms)
        obs["late_cancel_after_fill"] = "accepted"
    except Exception as exc:
        obs["late_cancel_after_fill"] = "refused:%s" % type(exc).__name__
    obs["persisted_events"] = [r[0] for r in conn.execute(
        "SELECT event_type FROM paper_oms_events ORDER BY sequence")]
    try:
        oms.list_states(conn)
        obs["list_states_after"] = "ok"
    except Exception as exc:
        obs["list_states_after"] = "raises %s: %s" % (type(exc).__name__, exc)
    conn.close()
    poisoned = obs["list_states_after"] != "ok"
    record("FI-15", "Eventos duplicados, fuera de orden y sobre-fill en trade_updates",
           "duplicado rechazado sin efectos; sobre-fill rechazado ANTES de persistir; OMS sigue legible",
           json.dumps(obs), "FAIL (evento venenoso persistido)" if poisoned else "PASS",
           "_append valida la cadena pero no el invariante de cantidad; _project lo comprueba al leer")


def main():
    for fn in (fi01_live_endpoint, fi02_submit_faults, fi03_dashboard_counts_submitting, fi04_recovery,
               fi05_permits, fi06_forged_preflight, fi07_reservations, fi08_storage, fi09_clock_skew,
               fi10_process_lock, fi11_kill_switch_locked, fi12_dashboard, fi13_secret_store,
               fi14_preflight_negative, fi15_events):
        try:
            fn()
        except Exception as exc:  # keep running other probes
            import traceback
            record(fn.__name__, "probe crashed", "-", "%s: %s" % (type(exc).__name__, exc), "ERROR",
                   traceback.format_exc()[-600:])
    with open(os.path.join(WORK, "fault_injection.json"), "w", encoding="utf-8") as fh:
        json.dump(RESULTS, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
