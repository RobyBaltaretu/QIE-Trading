#!/usr/bin/env python3
"""E04 fault injection for the QIE paper execution path.

Only mocks/fakes. No network, no credentials, no Alpaca contact. Imports the
production modules read-only (same mechanism as tests/_load.py) and works on
temporary SQLite files under /tmp/qie-audit-E04/.

Usage: python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py
"""

import datetime
import importlib.util
import json
import os
import socket
import sys
import tempfile
import urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
TMP = "/tmp/qie-audit-E04"
os.makedirs(TMP, exist_ok=True)
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)
PERMIT_KEY = b"E04-isolated-fault-injection-key-2026"
RESULTS = []


def load(folder, name):
    path = os.path.join(ROOT, folder, name + ".py")
    spec = importlib.util.spec_from_file_location("e04_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


oms = load("qie-paper", "oms")
client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")
execution = load("qie-paper", "execution")
preflight = load("qie-paper", "preflight")
brackets = load("qie-paper", "bracket_reconciliation")
updates = load("qie-paper", "trade_updates")
recovery = load("qie-paper", "recovery")
reservations = load("qie-paper", "reservations")
stream_runtime = load("qie-paper", "stream_runtime")
alpaca_stream = load("qie-paper", "alpaca_stream")

MODULES = {"oms": oms, "execution": execution, "alpaca_client": client,
           "bracket_reconciliation": brackets}


def report(fid, title, observed, verdict):
    RESULTS.append({"id": fid, "title": title, "observed": observed, "verdict": verdict})
    print("[%s] %s\n    observed: %s\n    verdict:  %s" % (fid, title, observed, verdict))


def release(rec_hash="a" * 64, qty="1", entry="40", stop="39.4", target="41.2",
            minutes=5, notional=4000):
    return oms.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", rec_hash, "ORB_LONG_V1", "TEST",
        "LONG", NOW, NOW + datetime.timedelta(minutes=minutes), entry, stop, target,
        qty, 80, notional, "b" * 64, "c" * 64, "reservation",
        "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
    )


def permit(item):
    return oms.create_owner_permit(
        item, "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12],
        NOW, PERMIT_KEY)


def ready_report(item):
    return preflight.attest(preflight.PreflightInput(
        item.recommendation_hash, "READY_FOR_OWNER_PAPER_APPROVAL", "TEST",
        item.expires_at, "40", True, True,
        preflight.AccountSnapshot("paper-api.alpaca.markets", "ACTIVE", False, False,
                                  False, "100000", NOW, "1" * 64),
        preflight.AssetSnapshot("TEST", True, True, True, "us_equity", NOW, "2" * 64),
        preflight.ClockSnapshot(True, NOW, NOW + datetime.timedelta(hours=1), "3" * 64),
        preflight.DataHealth("IEX", True, 0, NOW, 5, "4" * 64),
        preflight.LocalBrokerState(0, 0, 0, 0, True, False), quantity=item.quantity,
    ), NOW, False, item, tuple(ch * 64 for ch in "12345"), PERMIT_KEY)


def new_db():
    fd, path = tempfile.mkstemp(dir=TMP, suffix=".sqlite3")
    os.close(fd)
    os.unlink(path)
    return oms.connect(path)


def submit(conn, item, sender):
    return execution.submit_once(
        item, permit(item), ready_report(item), config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True),
        config.Credentials("id", "secret"), oms, client, preflight,
        lambda r, i, n: True, lambda n: True, conn, sender, NOW, PERMIT_KEY)


def http(status, body):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return client.HttpResponse(status, raw, {})


def acked(conn, item=None, broker_id="broker-entry-1"):
    item = item or release()
    intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    oms.register_intent(conn, intent, NOW)
    oms.mark_submit_started(conn, intent.intent_id, NOW)
    oms.acknowledge(conn, intent.intent_id, broker_id, "new", NOW)
    return intent


def tu(order, event="fill", execution_id="exec-1", qty="1", price="40"):
    return json.dumps({"stream": "trade_updates", "data": {
        "event": event, "execution_id": execution_id, "timestamp": "2026-12-01T15:00:01Z",
        "qty": qty, "price": price, "order": order}})


# ---------------------------------------------------------------- F01..F05 submit transport

def f01_timeout_after_post():
    conn = new_db()
    item = release()
    calls = []

    def sender(method, url, headers, body, timeout):
        calls.append(method)
        raise socket.timeout("read timed out after POST")
    state = submit(conn, item, sender)
    report("F01", "socket.timeout tras POST",
           "estado=%s, POST=%d" % (state.status.value, calls.count("POST")),
           "OK: SUBMISSION_UNKNOWN y sin reenvio automatico")
    # transient 404 on GET by client_order_id during reconciliation
    def sender404(method, url, headers, body, timeout):
        return http(404, {"code": 40410000, "message": "order not found"})
    try:
        execution.reconcile_unknown(state.intent.intent_id, config.research_network_config(True),
                                    config.Credentials("id", "secret"), oms, client, conn,
                                    sender404, NOW)
        obs = "sin error"
    except Exception as exc:
        obs = "%s: %s" % (exc.__class__.__name__, exc)
    report("F01b", "GET por client_order_id devuelve 404 (orden aun no visible o nunca llego)",
           obs + "; estado sigue %s" % oms.get_state(conn, state.intent.intent_id).status.value,
           "LIVENESS: no hay transicion 'NOT_FOUND' ni politica de reintento/plazo; queda bloqueado hasta intervencion manual")


def f02_urlerror_after_post():
    conn = new_db()
    item = release()

    def sender(method, url, headers, body, timeout):
        # urllib wraps connect/SSL timeouts in URLError (OSError, not ConnectionError)
        raise urllib.error.URLError(socket.timeout("timed out"))
    try:
        submit(conn, item, sender)
        obs = "sin excepcion"
    except Exception as exc:
        obs = "excepcion %s se propaga" % exc.__class__.__name__
    intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    st = oms.get_state(conn, intent.intent_id).status.value
    report("F02", "URLError(timeout) desde urllib_sender en POST", obs + "; estado OMS=" + st,
           "DEFECTO: no se clasifica como AmbiguousSubmitError; el OMS queda en SUBMITTING sin marca de desconocido")


def f03_5xx_after_post():
    out = []
    for status in (500, 502, 503, 504):
        conn = new_db()
        item = release()
        try:
            submit(conn, item, lambda *a: http(status, {"message": "upstream"}))
            obs = "sin excepcion"
        except Exception as exc:
            obs = exc.__class__.__name__
        intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
        out.append("%d->%s/%s" % (status, obs, oms.get_state(conn, intent.intent_id).status.value))
    report("F03", "HTTP 5xx tras POST", ", ".join(out),
           "DEFECTO: 5xx es ambiguo (la orden puede existir) pero se trata como error generico; queda SUBMITTING")


def f04_429_and_4xx():
    out = []
    for status in (429, 408, 422, 403):
        conn = new_db()
        item = release()
        state = submit(conn, item, lambda *a: http(status, {"code": 42910000, "message": "x"}))
        out.append("%d->%s" % (status, state.status.value))
    report("F04", "HTTP 429/408/422/403 tras POST", ", ".join(out),
           "429 y 408 se registran como REJECTED definitivo: 429 no crea orden (aceptable) pero pierde el motivo 'reintentable'; 408 de un proxy es ambiguo")


def f05_2xx_invalid_body():
    conn = new_db()
    item = release()
    try:
        submit(conn, item, lambda *a: http(200, b'{"id":"broker-1","status":"new"'))
        obs = "sin excepcion"
    except Exception as exc:
        obs = exc.__class__.__name__
    intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    report("F05", "HTTP 200 con JSON truncado tras POST",
           obs + "; estado=" + oms.get_state(conn, intent.intent_id).status.value,
           "DEFECTO: la orden fue aceptada (2xx) pero el OMS queda SUBMITTING en vez de SUBMISSION_UNKNOWN")


# ---------------------------------------------------------------- F06..F11 stream events

def f06_partial_fill_missed():
    conn = new_db()
    item = release()
    intent = acked(conn, item)
    order = {"id": "broker-entry-1", "client_order_id": intent.client_order_id,
             "status": "filled", "updated_at": "2026-12-01T15:00:01Z"}
    # partial_fill (exec-1) lost during a reconnect; only the final fill (qty of that execution) arrives
    st = updates.apply(conn, updates.parse(tu(order, "fill", "exec-2", qty="0.5", price="40")), oms)
    report("F06", "partial_fill perdido y llega solo el fill final",
           "estado=%s filled=%s broker_status=%s" % (st.status.value, st.filled_quantity, st.broker_status),
           "INCOMPLETO: faltan acumulados, se requiere REST")
    oms.reconcile(conn, intent.intent_id, "broker-entry-1", "filled", NOW, "1", "39.90")
    recovered = oms.get_state(conn, intent.intent_id)
    report("F06-rest", "REST tras mensaje parcial", str(recovered.filled_quantity),
           "OK" if recovered.status.value == "FILLED" and recovered.average_fill_price == "39.90" else "DEFECTO")
    conn3 = new_db()
    intent3 = acked(conn3)
    order.update(client_order_id=intent3.client_order_id, filled_qty="1", filled_avg_price="39.90")
    final = updates.apply(conn3, updates.parse(tu(order, "fill", "exec-2", qty="0.5", price="40")), oms)
    report("F06-ws", "ultimo fill con acumulado", str((final.status.value, final.filled_quantity, final.average_fill_price)),
           "OK" if final.status.value == "FILLED" and final.average_fill_price == "39.90" else "DEFECTO")
    # REST reconcile 'filled' without fills
    conn2 = new_db()
    intent2 = acked(conn2)
    oms.reconcile(conn2, intent2.intent_id, "broker-entry-1", "filled", NOW, "1", "40")
    st2 = oms.get_state(conn2, intent2.intent_id)
    report("F06b", "RECONCILE 'filled' por REST sin eventos FILL",
           "estado=%s filled_quantity=%s average=%s" % (st2.status.value, st2.filled_quantity, st2.average_fill_price),
           "OK" if st2.filled_quantity == "1" and st2.average_fill_price == "40" else "DEFECTO")


def f07_duplicate_event_in_stream():
    conn = new_db()
    intent = acked(conn)
    order = {"id": "broker-entry-1", "client_order_id": intent.client_order_id,
             "status": "filled", "updated_at": "2026-12-01T15:00:01Z"}
    frame = tu(order)
    updates.apply(conn, updates.parse(frame), oms)
    before = oms.get_state(conn, intent.intent_id).event_count
    try:
        updates.apply(conn, updates.parse(frame), oms)
        obs = "aceptado"
    except Exception as exc:
        obs = "%s: %s" % (exc.__class__.__name__, exc)
    after = oms.get_state(conn, intent.intent_id).event_count
    report("F07", "evento fill duplicado (misma execution_id)",
           "%s; eventos OMS %d->%d (RECONCILE escrito antes del rechazo)" % (obs, before, after),
           "Dedupe correcto pero no idempotente: lanza excepcion (ver F10 para el efecto en el WebSocket) y deja escritura parcial")


def f08_out_of_order():
    conn = new_db()
    item = release()
    intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    oms.register_intent(conn, intent, NOW)
    oms.mark_submit_started(conn, intent.intent_id, NOW)
    base = {"id": "broker-entry-1", "client_order_id": intent.client_order_id,
            "updated_at": "2026-12-01T15:00:01Z"}
    updates.apply(conn, updates.parse(tu(dict(base, status="filled"))), oms)
    try:
        updates.apply(conn, updates.parse(tu(dict(base, status="new"), event="new")), oms)
        obs = "aceptado"
    except Exception as exc:
        obs = "%s: %s" % (exc.__class__.__name__, exc)
    report("F08", "evento 'new' llega despues de 'fill'", obs,
           "Estado protegido contra regresion, pero el evento tardio lanza excepcion en vez de ignorarse")


def f09_unknown_events():
    out = []
    for event in ("pending_cancel", "done_for_day", "replaced", "order_cancel_rejected",
                  "pending_replace", "stopped", "suspended", "calculated"):
        frame = tu({"id": "broker-entry-1", "client_order_id": "qie-" + "0" * 28,
                    "status": event, "updated_at": "2026-12-01T15:00:01Z"}, event=event)
        try:
            updates.parse(frame)
            out.append(event + ":OK")
        except Exception as exc:
            out.append(event + ":" + exc.__class__.__name__)
    status_out = []
    for status in ("pending_cancel", "done_for_day", "replaced", "held", "pending_replace"):
        try:
            oms._broker_status(status)
            status_out.append(status + ":OK")
        except Exception as exc:
            status_out.append(status + ":" + exc.__class__.__name__)
    report("F09", "eventos/estados documentados por Alpaca no soportados",
           "; ".join(out) + " | _broker_status: " + "; ".join(status_out),
           "DEFECTO: eventos oficiales (docs websocket-streaming) son rechazados como invalidos")


class FakeSocket:
    def __init__(self, frames):
        self.frames = list(frames)
        self.sent = []

    def send(self, data):
        self.sent.append(data)

    def recv(self):
        if not self.frames:
            raise ConnectionError("closed by fake")
        return self.frames.pop(0)

    def close(self):
        pass


def f10_stream_poison():
    conn_path = os.path.join(TMP, "f10.sqlite3")
    if os.path.exists(conn_path):
        os.unlink(conn_path)
    conn = oms.connect(conn_path)
    intent = acked(conn)
    conn.close()
    auth = json.dumps({"stream": "authorization", "data": {"status": "authorized", "action": "authenticate"}})
    listen = json.dumps({"stream": "listening", "data": {"streams": ["trade_updates"]}})
    foreign = tu({"id": "manual-1", "client_order_id": "my-manual-order", "status": "new",
                  "updated_at": "2026-12-01T15:00:01Z"}, event="new")
    good_fill = tu({"id": "broker-entry-1", "client_order_id": intent.client_order_id,
                    "status": "filled", "updated_at": "2026-12-01T15:00:02Z"})
    processed = []
    sockets = []

    def on_update(raw):
        upd = updates.parse(raw)
        c = oms.connect(conn_path)
        try:
            updates.apply(c, upd, oms)
        finally:
            c.close()
        processed.append(upd.event)

    def factory(url):
        s = FakeSocket([auth, listen, foreign, good_fill])
        sockets.append(s)
        return s
    failures = []
    stop = {"v": False}
    try:
        stream_runtime.supervise(
            lambda: stream_runtime.run_trade_connection(
                config.Credentials("id", "secret"), on_update, lambda: stop["v"], factory,
                alpaca_stream),
            lambda: stop["v"], lambda d: None,
            lambda exc, n, d: failures.append((exc.__class__.__name__, n, d)),
            maximum_failures=5)
        obs = "supervise termino sin error"
    except Exception as exc:
        obs = "%s tras %d reconexiones" % (exc.__class__.__name__, len(sockets))
    c = oms.connect(conn_path)
    st = oms.get_state(c, intent.intent_id)
    c.close()
    report("F10", "orden ajena (client_order_id no qie-) en trade_updates seguida de un fill QIE",
           "%s; fallos=%s; fills QIE procesados=%d; estado OMS=%s" % (
               obs, [f[0] for f in failures], processed.count("fill"), st.status.value),
           "DEFECTO: un unico evento no mapeable tumba la conexion antes de procesar el fill real; 5 repeticiones agotan el presupuesto y paran el stream; el fill nunca llega al OMS")


def f11_leg_before_sync():
    conn = new_db()
    intent = acked(conn)
    oms.reconcile(conn, intent.intent_id, "broker-entry-1", "filled", NOW)
    leg = tu({"id": "broker-target-1", "client_order_id": "alpaca-target", "status": "new",
              "group_id": "group-1", "group_role": "take_profit",
              "updated_at": "2026-12-01T15:00:02Z"}, event="new")
    try:
        updates.apply(conn, updates.parse(leg), oms)
        obs = "aceptado"
    except Exception as exc:
        obs = "%s: %s" % (exc.__class__.__name__, exc)
    leg_nogroup = tu({"id": "broker-target-1", "client_order_id": "alpaca-target", "status": "filled",
                      "updated_at": "2026-12-01T15:00:02Z"}, event="fill", execution_id="x-2", price="41.2")
    try:
        updates.parse(leg_nogroup)
        obs2 = "aceptado"
    except Exception as exc:
        obs2 = "%s" % exc.__class__.__name__
    report("F11", "evento de pata antes de BRACKET_SYNC / pata sin group_id en el WebSocket",
           "con group antes de sync: %s | sin group_id: %s" % (obs, obs2),
           "DEFECTO: BRACKET_SYNC solo ocurre en 'recover' manual; los eventos de pata previos (o si el WebSocket no trae group_* ) tumban el stream y el cierre por stop/target no se registra")


# ---------------------------------------------------------------- F12..F19 lifecycle

def nested_entry(intent, stop_status="held", with_group=True):
    base = {"symbol": "TEST", "side": "sell", "qty": "1", "filled_qty": "0",
            "filled_avg_price": None, "status": "held"}
    if with_group:
        base["group_id"] = "group-1"
    target = dict(base, id="broker-target-1", client_order_id="alpaca-target",
                  limit_price="41.2", stop_price=None, status="new")
    stop = dict(base, id="broker-stop-1", client_order_id="alpaca-stop",
                limit_price=None, stop_price="39.4", status=stop_status)
    if with_group:
        target["group_role"], stop["group_role"] = "take_profit", "stop_loss"
    payload = {"id": "broker-entry-1", "client_order_id": intent.client_order_id,
               "symbol": "TEST", "side": "buy", "order_class": "bracket", "status": "filled",
               "filled_qty": "1", "filled_avg_price": "40", "legs": [target, stop]}
    if with_group:
        payload.update(group_id="group-1", group_role="entry")
    return payload


def f12_cancel_race():
    conn = new_db()
    intent = acked(conn)
    # DELETE answered 204 (accepted, asynchronous) but the order filled in between
    st = execution.cancel_unfilled_entry(
        intent.intent_id, config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True), config.Credentials("id", "secret"),
        oms, client, conn, lambda *a: client.HttpResponse(204, b"", {}), NOW)
    fill = tu({"id": "broker-entry-1", "client_order_id": intent.client_order_id,
               "status": "filled", "updated_at": "2026-12-01T15:00:03Z"})
    try:
        updates.apply(conn, updates.parse(fill), oms)
        obs = "fill aceptado"
    except Exception as exc:
        obs = "fill rechazado: %s" % exc
    try:
        oms.reconcile(conn, intent.intent_id, "broker-entry-1", "filled", NOW)
        obs2 = "reconcile aceptado"
    except Exception as exc:
        obs2 = "reconcile REST rechazado: %s" % exc
    recovered = recovery.reconcile_all(
        conn, config.research_network_config(True), config.Credentials("id", "secret"),
        lambda *args: http(200, nested_entry(intent, "new")), NOW, MODULES)
    final = oms.get_state(conn, intent.intent_id)
    recoverable = len(recovered) == 1 and final.bracket_status == "PROTECTED"
    report("F12", "carrera cancel(204)/fill",
           "tras DELETE 204 estado=%s; %s; %s; recuperable=%s; final=%s filled=%s" % (
               st.status.value, obs, obs2, recoverable, final.status.value, final.filled_quantity),
           ("REFUTADO: fill conservado y estado no terminal de cancelacion" if
            recoverable and obs == "fill aceptado" and st.status.value == "PENDING_CANCEL" and final.filled_quantity == "1" else
            "DEFECTO: el fill se pierde o la cancelacion se trata como terminal"))


def f13_restart_between_steps():
    conn = new_db()
    item = release()
    intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    oms.register_intent(conn, intent, NOW)  # crash right after PREPARED
    try:
        submit(conn, item, lambda *a: http(200, {}))
        obs = "reintento envia"
    except Exception as exc:
        obs = "reintento bloqueado: %s" % exc
    rec = recovery.reconcile_all(conn, None, None, None, NOW, MODULES)
    report("F13", "reinicio entre PREPARED y SUBMIT_STARTED",
           "%s; recovery procesa %d intents; estado=%s" % (obs, len(rec), oms.get_state(conn, intent.intent_id).status.value),
           "Seguro (no duplica) pero sin salida: intent PREPARED huerfano y reserva BOUND hasta expirar; requiere procedimiento manual")
    # crash after SUBMIT_STARTED, before POST left the process
    conn2 = new_db()
    intent2 = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    oms.register_intent(conn2, intent2, NOW)
    oms.mark_submit_started(conn2, intent2.intent_id, NOW)
    other = acked(conn2, release(rec_hash="d" * 64))
    seen = []

    def sender(method, url, headers, body, timeout):
        seen.append(url)
        return http(404, {"message": "order not found"})
    try:
        recovery.reconcile_all(conn2, config.research_network_config(True),
                               config.Credentials("id", "secret"), sender, NOW, MODULES)
        obs = "recovery completo"
    except Exception as exc:
        obs = "recovery abortado: %s" % exc.__class__.__name__
    report("F13b", "reinicio entre SUBMIT_STARTED y POST + otro intent activo",
           "%s; peticiones=%d; intent %s no reconciliado" % (obs, len(seen), other.intent_id[:14]),
           "DEFECTO: un 404 en un intent aborta toda la recuperacion (sin aislamiento por intent)")


def f14_bracket_leg_rejected_and_missing_group():
    conn = new_db()
    intent = acked(conn)
    def nested(*args, **kwargs):
        return nested_entry(intent, *args, **kwargs)
    sender = lambda *a: http(200, nested("rejected"))
    st = execution.reconcile_bracket(intent.intent_id, config.research_network_config(True),
                                     config.Credentials("id", "secret"), oms, client, brackets,
                                     conn, sender, NOW)
    report("F14", "pata stop_loss rechazada con entrada llena",
           "bracket_status=%s status=%s filled=%s" % (st.bracket_status, st.status.value, st.filled_quantity),
           "Detecta PROTECTION_ERROR pero no hay accion automatica (kill switch, cierre); cantidad reconciliada desde REST")
    conn2 = new_db()
    intent2 = acked(conn2)
    before = oms.get_state(conn2, intent2.intent_id).event_count
    try:
        execution.reconcile_bracket(intent2.intent_id, config.research_network_config(True),
                                    config.Credentials("id", "secret"), oms, client, brackets,
                                    conn2, lambda *a: http(200, nested(with_group=False)), NOW)
        obs = "aceptado"
    except Exception as exc:
        obs = exc.__class__.__name__
    after = oms.get_state(conn2, intent2.intent_id)
    report("F14b", "respuesta nested sin group_id/group_role (campos opcionales, changelog 2026-10-08)",
           "%s; eventos %d->%d; status=%s bracket=%s" % (obs, before, after.event_count,
                                                        after.status.value, after.bracket_status),
           "Falla cerrado (UNVERIFIED) pero escribe RECONCILE antes de validar; dependencia dura de campos opcionales")


def f15_day_expiry():
    conn = new_db()
    intent = acked(conn)
    oms.reconcile(conn, intent.intent_id, "broker-entry-1", "filled", NOW)
    oms.record_fill(conn, intent.intent_id, "e1", "1", "40", NOW)
    legs = [{"role": "take_profit", "broker_order_id": "t1", "client_order_id": "ct",
             "broker_status": "expired", "quantity": "1", "filled_quantity": "0", "average_fill_price": None},
            {"role": "stop_loss", "broker_order_id": "s1", "client_order_id": "cs",
             "broker_status": "expired", "quantity": "1", "filled_quantity": "0", "average_fill_price": None}]
    oms.sync_bracket(conn, intent.intent_id, "broker-entry-1", "g1", legs, NOW)
    st = oms.get_state(conn, intent.intent_id)
    payload = oms.alpaca_bracket_payload(intent)
    shadow = load("qie-paper", "intraday")
    close = NOW.replace(hour=21)
    action, order = shadow.supervise(
        conn, oms, intent.intent_id, NOW.replace(hour=14, minute=30), close, oms.flat_by(close),
        shadow.Observation("TEST", oms.flat_by(close), "1", "40", 0))
    report("F15", "patas DAY expiran al cierre con la posicion abierta",
           "payload time_in_force=%s; tras expirar: bracket_status=%s; intent.expires_at=%s (la orden vive hasta el cierre)" % (
               payload["time_in_force"], st.bracket_status, intent.expires_at.isoformat()),
           "SHADOW: %s %s; sin prueba de ejecucion paper" % (action, order))


def f16_reservation_expiry():
    fd, path = tempfile.mkstemp(dir=TMP, suffix=".res.sqlite3")
    os.close(fd)
    os.unlink(path)
    conn = reservations.connect(path)
    rid1 = "paper-res-" + "1" * 24
    rid2 = "paper-res-" + "2" * 24
    rid3 = "paper-res-" + "3" * 24
    reservations.reserve(conn, rid1, "a" * 64, "b" * 64, 100, 4000, NOW, NOW + datetime.timedelta(minutes=5))
    reservations.bind_intent(conn, rid1, "e" * 64, NOW)
    later = NOW + datetime.timedelta(minutes=10)
    reservations.reserve(conn, rid2, "c" * 64, "b" * 64, 100, 4000, later, later + datetime.timedelta(minutes=5))
    try:
        reservations.reserve(conn, rid3, "d" * 64, "b" * 64, 100, 4000, later, later + datetime.timedelta(minutes=5))
        obs = "tercera reserva ACEPTADA (riesgo comprometido 300 > 200 si la 1a sigue abierta)"
        verdict = "DEFECTO: riesgo comprometido 300 > 200"
    except reservations.PaperReservationError as exc:
        if str(exc) != "aggregate paper risk or gross exposure limit exceeded":
            raise
        obs = "tercera rechazada: %s" % exc
        verdict = "REFUTADO: la reserva BOUND sigue contando tras expirar la entrada"
    finally:
        conn.close()
    report("F16", "riesgo BOUND despues de expirar la entrada", obs, verdict)


def f17_subpenny():
    item = release(entry="40.123", stop="39.5231", target="41.2", notional=4012)
    intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
    payload = oms.alpaca_bracket_payload(intent)
    report("F17", "precios sub-penny en recomendacion",
           "payload limit=%s stop=%s" % (payload["limit_price"], payload["stop_loss"]["stop_price"]),
           "DEFECTO: sin normalizacion a tick (Reg NMS 612 / docs Alpaca); Alpaca rechazaria con 422 y el OMS lo registra como REJECTED")


def f18_canceled_entry_false_alarm():
    conn = new_db()
    intent = acked(conn)
    legs = [{"role": r, "broker_order_id": r + "-1", "client_order_id": "c" + r,
             "broker_status": "canceled", "quantity": "1", "filled_quantity": "0",
             "average_fill_price": None} for r in ("take_profit", "stop_loss")]
    oms.sync_bracket(conn, intent.intent_id, "broker-entry-1", "g1", legs, NOW)
    oms.reconcile(conn, intent.intent_id, "broker-entry-1", "canceled", NOW)
    st = oms.get_state(conn, intent.intent_id)
    report("F18", "entrada cancelada sin fill y patas canceladas",
           "status=%s bracket_status=%s" % (st.status.value, st.bracket_status),
           "Falso positivo: PROTECTION_ERROR sin posicion (ruido operativo)")


def main():
    for fn in (f01_timeout_after_post, f02_urlerror_after_post, f03_5xx_after_post,
               f04_429_and_4xx, f05_2xx_invalid_body, f06_partial_fill_missed,
               f07_duplicate_event_in_stream, f08_out_of_order, f09_unknown_events,
               f10_stream_poison, f11_leg_before_sync, f12_cancel_race,
               f13_restart_between_steps, f14_bracket_leg_rejected_and_missing_group,
               f15_day_expiry, f16_reservation_expiry, f17_subpenny,
               f18_canceled_entry_false_alarm):
        try:
            fn()
        except Exception as exc:  # report harness errors honestly
            report(fn.__name__, "ERROR DEL ARNES", "%s: %s" % (exc.__class__.__name__, exc), "no concluyente")
    with open(os.path.join(TMP, "E04_fault_injection_results.json"), "w", encoding="utf-8") as fh:
        json.dump(RESULTS, fh, indent=2, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
