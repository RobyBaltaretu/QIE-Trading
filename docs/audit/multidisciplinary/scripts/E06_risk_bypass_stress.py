#!/usr/bin/env python3
"""E06 (CRO) - pruebas adversariales aisladas sobre controles de riesgo de QIE.

No modifica el repo, no usa red ni credenciales. Escribe solo en /tmp/qie-audit-E06.
Uso: python3 docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py
Cada prueba imprime OBSERVADO y si confirma (CONFIRMA) o refuta (REFUTA) la hipótesis.
"""
import datetime
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import threading
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
TMP = "/tmp/qie-audit-E06"
os.makedirs(TMP, exist_ok=True)
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)
RESULTS = []


def load(directory, name):
    path = os.path.join(ROOT, directory, name + ".py")
    spec = importlib.util.spec_from_file_location("e06_%s_%s" % (directory.replace("-", "_"), name), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def report(test_id, hypothesis, observed, confirmed):
    RESULTS.append({"id": test_id, "hypothesis": hypothesis, "observed": observed,
                    "verdict": "CONFIRMA" if confirmed else "REFUTA"})
    print("[%s] %s\n    OBSERVADO: %s\n    -> %s" % (test_id, hypothesis, observed,
                                                  "CONFIRMA" if confirmed else "REFUTA"))


gateway = load("trader-risk", "gateway")
tr_res = load("trader-risk", "reservations")
check = (load("trader-risk", "check") if os.path.isfile(
    os.path.join(ROOT, "trader-risk", "check.py")) else None)
sizing = load("qie-research", "sizing")
policy = load("qie-research", "policy")
pit = load("qie-research", "point_in_time")
paper_res = load("qie-paper", "reservations")
ledger = load("qie-paper", "risk_ledger")
recommendation = load("qie-paper", "recommendation")
oms = load("qie-paper", "oms")
orch = load("qie-paper", "paper_orchestrator")
MODULES = {"sizing": sizing, "reservations": paper_res,
           "recommendation": recommendation, "risk_gateway": gateway}
RISK = policy.DEFAULT_POLICY.risk


def fx(rate="0.92", event_at=None, available_at=None):
    return pit.FxRate("qie.fx-rate.v1", "USD", "EUR",
                      event_at or NOW - datetime.timedelta(days=1),
                      available_at or NOW - datetime.timedelta(hours=1), rate, "a" * 64)


def sreq(rid="rec-1", entry="40", stop="39.2", **kw):
    values = dict(schema_version=sizing.SIZING_SCHEMA, request_id=rid, mode=sizing.RESEARCH_ONLY,
                  symbol="TEST", sector="TECH", side="LONG", decision_at=NOW,
                  entry_price_usd=entry, stop_price_usd=stop, current_open_risk_minor=0,
                  current_daily_loss_minor=0, current_weekly_loss_minor=0, current_drawdown_minor=0,
                  current_gross_exposure_minor=0, current_symbol_exposure_minor=0,
                  current_sector_exposure_minor=0, open_positions=0, existing_symbol_position=False)
    values.update(kw)
    return sizing.SizingRequest(**values)


def proposal(rid="rec-1", entry="40", stop="39.2", target="41.2", expires=None):
    return orch.Proposal(rid, "ORB_LONG_V1", "TEST", "TECH", NOW,
                         expires or NOW + datetime.timedelta(minutes=5), entry, stop, target,
                         "CANDIDATE", "b" * 64, "QUANT_GATE_PASS", "c" * 64, 320, "0.03", "1.4",
                         "5", True, "UPWARD_TREND", "d" * 64, "e" * 64, "f" * 64,
                         )


def good_gateway_snapshot(rid="rec-1"):
    quote = gateway.QuoteSnapshot(
        "TEST", 39.99, 40.01, NOW - datetime.timedelta(seconds=2),
        NOW - datetime.timedelta(seconds=1), "IEX")
    return gateway.RiskSnapshot(
        gateway.SCHEMA_VERSION, rid, gateway.RESEARCH_ONLY, NOW, "TEST", "LONG",
        40.0, 39.2, 41.2, quote, True, True, True)


# T01: el gateway no se invoca en el camino paper; veredicto codificado.
def t01():
    # Un snapshot que el gateway bloquearía (kill switch + cotización de hace 20 min)
    snap = gateway.RiskSnapshot(gateway.SCHEMA_VERSION, "s1", gateway.RESEARCH_ONLY, NOW, "TEST", "LONG",
                                40.0, 39.2, 41.2,
                                gateway.QuoteSnapshot("TEST", 39.99, 40.01, NOW - datetime.timedelta(minutes=20),
                                                      NOW - datetime.timedelta(minutes=20), "IEX"),
                                True, True, True, kill_switch=True)
    gw = gateway.evaluate(snap)
    conn = paper_res.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "r.sqlite3"))
    try:
        prepared = orch.prepare(proposal(), sreq(), RISK, fx(), conn, MODULES, NOW, snap)
        outcome = prepared.card.status.value
    except orch.PaperOrchestratorError as exc:
        outcome = "BLOCK:" + str(exc)
    src = open(os.path.join(ROOT, "qie-paper", "paper_orchestrator.py"), encoding="utf-8").read()
    hard = '"PASS_RESEARCH", risk_decision_hash' in src
    report("T01", "El Risk Gateway no participa en prepare(): el veredicto PASS_RESEARCH está codificado",
           "gateway.evaluate(kill_switch, quote 20 min)=%s/%s; prepare() -> %s; literal en código=%s"
           % (gw.verdict.value, gw.reason_codes[0].value, outcome, hard),
           outcome == "READY_FOR_OWNER_PAPER_APPROVAL" and hard)


# T02: límite diario es 'stop tras rebasar', no 'presupuesto restante'.
def t02():
    d = sizing.size_long(sreq(entry="40", stop="39", current_daily_loss_minor=299,
                              current_weekly_loss_minor=599), RISK, fx(), fractional_precision=0)
    worst = 299 + d.risk_minor
    report("T02", "Con pérdida diaria 2,99 EUR y semanal 5,99 EUR se autoriza una operación nueva (pérdida planificada > 3/6 EUR)",
           "outcome=%s qty=%s risk_minor=%s -> pérdida diaria posible al stop=%s cent (límite 300), semanal=%s (límite 600)"
           % (d.outcome.value, d.quantity, d.risk_minor, worst, 599 + d.risk_minor),
           d.outcome.value == "SIZED_RESEARCH" and worst > 300)


# T03: el risk ledger nunca recibe liquidaciones desde código productivo.
def t03():
    hits = []
    for base, _dirs, files in os.walk(ROOT):
        relative_parts = os.path.relpath(base, ROOT).split(os.sep)
        if any(part in ("tests", "audit-tests", "docs", ".git")
               for part in relative_parts):
            _dirs[:] = []
            continue
        for f in files:
            if f.endswith(".py"):
                p = os.path.join(base, f)
                txt = open(p, encoding="utf-8", errors="ignore").read()
                if "record_settlement(" in txt and not p.endswith("risk_ledger.py"):
                    hits.append(os.path.relpath(p, ROOT))
    conn = ledger.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "risk.sqlite3"))
    st = ledger.state(conn, NOW)
    report("T03", "record_settlement no tiene llamadores productivos: pérdidas diaria/semanal/drawdown permanecen en 0",
           "llamadores fuera de tests=%s; estado ledger vacío: daily=%s execution_allowed=%s"
           % (hits, st.daily_loss_minor, st.execution_allowed), not hits)


# T04: reserva caduca mientras la posición sigue abierta -> el riesgo agregado deja de contar.
def t04():
    conn = paper_res.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "r.sqlite3"))
    ids = []
    t = NOW
    for i in range(4):
        rid = paper_res.derive_reservation_id("rec-%d" % i, ("%x" % (i + 10)) * 64 if False else format(i + 1, "x") * 64)
        try:
            paper_res.reserve(conn, rid, format(i + 10, "x")[-1] * 64, format(i + 1, "x") * 64, 100, 5000,
                              t, t + datetime.timedelta(minutes=5))
            # BOUND models an accepted intent that may remain open after entry expiry.
            paper_res.bind_intent(conn, rid, format(i + 1, "x") * 64, t)
            ids.append(rid)
        except paper_res.PaperReservationError:
            pass
        t = t + datetime.timedelta(minutes=6)  # la anterior ya ha caducado (posición podría seguir abierta)
    total = conn.execute("SELECT COALESCE(SUM(risk_minor),0), COALESCE(SUM(notional_minor),0) FROM paper_risk_reservations WHERE status = 'BOUND'").fetchone()
    report("T04", "Las reservas caducan por TTL de la recomendación, no al cerrar la posición; el límite de 2 EUR deja de proteger",
           "%s reservas BOUND aceptadas en 18 min; riesgo=%s notional=%s (límites 200/40000)"
           % (len(ids), *total), total[0] > 200)


# T05: concurrencia de reservas (qie-paper) con conexiones independientes.
def t05():
    path = os.path.join(tempfile.mkdtemp(dir=TMP), "r.sqlite3")
    paper_res.connect(path).close()
    ok, err = [], []

    def worker(i):
        c = paper_res.connect(path)
        try:
            rid = paper_res.derive_reservation_id("cc-%d" % i, format(i % 15 + 1, "x") * 63 + format(i % 16, "x"))
            paper_res.reserve(c, rid, format(i % 16, "x") * 63 + "a", format(i % 15 + 1, "x") * 63 + format(i % 16, "x"),
                              60, 1000, NOW, NOW + datetime.timedelta(minutes=5))
            ok.append(i)
        except Exception as exc:  # noqa
            err.append(type(exc).__name__ + ":" + str(exc)[:40])
        finally:
            c.close()
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
    [th.start() for th in threads]
    [th.join() for th in threads]
    c = paper_res.connect(path)
    total = c.execute("SELECT COALESCE(SUM(risk_minor),0) FROM paper_risk_reservations").fetchone()[0]
    report("T05", "16 reservas concurrentes de 0,60 EUR no superan 2 EUR agregados (se espera REFUTA = control correcto)",
           "aceptadas=%d, rechazadas=%d, riesgo total=%s cent (límite 200); errores ejemplo=%s"
           % (len(ok), len(err), total, sorted(set(err))[:2]), total > 200)


# T06: reinicio con otro runtime root reinicia kill switch y pérdidas.
def t06():
    a = ledger.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "risk.sqlite3"))
    ledger.activate_kill_switch(a, "test", NOW)
    ledger.record_settlement(a, "a" * 64, "2026-12-01", -300, NOW)
    sa = ledger.state(a, NOW)
    b = ledger.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "risk.sqlite3"))
    sb = ledger.state(b, NOW)
    a.close()
    b.close()
    runtime = load("qie-paper", "runtime")
    from unittest.mock import patch
    fixed = runtime.default_root()
    with patch.dict(os.environ, {"LOCALAPPDATA": TMP}):
        redirected = runtime.default_root() != fixed
        try:
            runtime.operator_root(TMP)
            redirected = True
        except runtime.RuntimeError:
            pass
    report("T06", "operator can redirect runtime via --runtime-root or LOCALAPPDATA",
           "isolated raw ledgers A kill=%s B allowed=%s; operator redirected=%s"
           % (sa.kill_switch, sb.execution_allowed, redirected), redirected)


# T07: FX sin límite de antigüedad ni de plausibilidad.
def t07():
    old = fx("0.92", event_at=NOW - datetime.timedelta(days=400), available_at=NOW - datetime.timedelta(days=399))
    d_old = sizing.size_long(sreq(entry="40", stop="39.2"), RISK, old, fractional_precision=0)
    tiny = sizing.size_long(sreq(entry="40", stop="39.2"), RISK, fx("0.0001"), fractional_precision=0)
    huge = sizing.size_long(sreq(entry="40", stop="39.2"), RISK, fx("100"), fractional_precision=0)
    real_eur_tiny = float(tiny.notional_usd) * 0.92
    report("T07", "Sizing acepta FX de hace 400 días y tipos absurdos (0,0001 / 100) sin bandas de plausibilidad",
           "FX 400d -> %s qty=%s; FX 0.0001 -> %s qty=%s notional=%s USD (~%.0f EUR reales, límite 125 EUR); FX 100 -> %s/%s"
           % (d_old.outcome.value, d_old.quantity, tiny.outcome.value, tiny.quantity, tiny.notional_usd,
              real_eur_tiny, huge.outcome.value, huge.reason.value),
           d_old.outcome.value == "SIZED_RESEARCH" and tiny.outcome.value == "SIZED_RESEARCH" and real_eur_tiny > 125)


# T08: "1 acción entera" no se impone; cantidad > 1.
def t08():
    d = sizing.size_long(sreq(entry="10", stop="9.85"), RISK, fx(), fractional_precision=0)
    report("T08", "Paper v1 'una acción entera' no está impuesto: el sizing whole-share produce >1 acción",
           "entry 10 / stop 9.85 -> qty=%s notional=%s USD risk=%s cent binding=%s"
           % (d.quantity, d.notional_usd, d.risk_minor, d.binding_limit), d.quantity > 1)


# T09: card/OMS no recalculan risk_minor desde precios -> confían en el número declarado.
def t09():
    item = recommendation.RecommendationInput(
        "rec-x", "ORB_LONG_V1", "TEST", "LONG", NOW, NOW + datetime.timedelta(minutes=5),
        "50", "40", "70", "1", 50, 4000, "CANDIDATE", "b" * 64, "QUANT_GATE_PASS", "c" * 64, 320,
        "0.03", "1.4", "5", True, "R", "d" * 64, "e" * 64, "f" * 64, "PASS_RESEARCH", "1" * 64,
        "2" * 64, "paper-res-xxxxxxxxxxxxxxxxxxxxxxxx", True, True, True, "3" * 64, "0.92", "d" * 64)
    card = recommendation.build_card(item, NOW)
    if "AMOUNT_MISMATCH" in card.reasons:
        report("T09", "card accepts forged amounts", str(card.reasons), False)
        return
    rel = recommendation.release_for_paper(card)
    permit_key = b"QIE-E06-test-only-owner-permit-key-32-bytes"
    permit = oms.create_owner_permit(rel.recommendation_hash,
                                      "AUTORIZO PAPER QIE %s" % rel.recommendation_hash[:12],
                                      NOW, permit_key)
    intent = oms.build_intent(rel, permit, NOW, permit_key)
    real = (Decimal("50") - Decimal("40")) * Decimal("0.92") * 100
    report("T09", "build_card/build_intent aceptan risk_minor=50 cuando (entry-stop)*qty*FX = %s cent (y notional declarado 4000 vs 50 USD)" % real,
           "card=%s intent=%s stop=%s" % (card.status.value, intent.intent_id, intent.stop_price),
           card.status.value == "READY_FOR_OWNER_PAPER_APPROVAL")


# T10: datos frescos/sesión abierta/autorización son booleanos auto-declarados en la propuesta.
def t10():
    conn = paper_res.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "r.sqlite3"))
    p = orch.prepare(proposal(rid="rec-b"), sreq(rid="rec-b"), RISK, fx(), conn,
                     MODULES, NOW, good_gateway_snapshot("rec-b"))
    try:
        orch.Proposal(**proposal()._asdict(), data_fresh=True, session_open=True,
                      paper_program_authorized=True, paper_authorization_hash="1"*64)
        accepted = True
    except TypeError:
        accepted = False
    report("T10", "paper_authorization_hash acepta cualquier hex de 64 ('1'*64) y data_fresh/session_open vienen del JSON de propuesta",
           "card=%s injected_fields_accepted=%s" % (p.card.status.value, accepted),
           accepted or p.card.status.value != "PREVIEW_ONLY")


# T11: gateway: TTL por defecto 900 s y lado SHORT aceptado.
def t11():
    q = gateway.QuoteSnapshot("TEST", 39.99, 40.01, NOW - datetime.timedelta(seconds=890),
                              NOW - datetime.timedelta(seconds=890), "IEX")
    s = gateway.RiskSnapshot(gateway.SCHEMA_VERSION, "s", gateway.RESEARCH_ONLY, NOW, "TEST", "SHORT",
                             40.0, 41.0, 38.0, q, True, True, True)
    d = gateway.evaluate(s)
    report("T11", "Gateway emite PASS_RESEARCH para un SHORT con cotización de 14 min 50 s (ni long-only ni frescura intradía)",
           "verdict=%s" % d.verdict.value, d.verdict.value == "PASS_RESEARCH")


# T12: ReservationBook confía en el string decision_verdict; no hay límites de exposición/posiciones.
def t12():
    book = tr_res.ReservationBook()
    pf = tr_res.PortfolioSnapshot(tr_res.PORTFOLIO_SCHEMA, "p", "acct", NOW, True, 1e6, 0.0, 1e6,
                                  (), (), tr_res.collection_hash(()), tr_res.collection_hash(()), 0.0, 0.0)
    r = tr_res.ReservationRequest(tr_res.RESERVATION_SCHEMA, "r1", tr_res.RESEARCH_ONLY, "p", "x", "PASS_RESEARCH",
                                  "y", 500.0, 900000.0, NOW, NOW + datetime.timedelta(minutes=5))
    res = book.reserve(pf, r, NOW)
    report("T12", "ReservationBook acepta un veredicto declarado como texto y solo limita riesgo diario+caja (sin exposición, símbolo, sector ni nº posiciones)",
           "outcome=%s riesgo=500 caja=900000" % res.outcome.value, res.outcome.value == "RESERVED_RESEARCH")


# T13: camino heredado trader-risk/check.py: defaults USD 50/150/75 %, live solo advierte.
def t13():
    if check is None:
        report("T13", "el check.py heredado no puede aprobar una cuenta LIVE",
               "ruta activa retirada; solo existe el archivo histórico deshabilitado", False)
        return
    orders = [{"symbol": "TSLA", "side": "buy", "qty": "8", "type": "market", "time_in_force": "day",
               "order_class": "bracket", "take_profit_limit_price": "370.04", "stop_loss_stop_price": "358.32",
               "plan": {"entry": 364.18, "stop": 358.32, "target": 370.04}}]
    now = check.parse_now("2026-10-19 10:15")
    res = check.check(orders, {"budget": 5000, "paper": False}, None, {}, None, None, now, None)
    report("T13", "check.py (gate heredado) da PASS a 46,88 USD de riesgo en cuenta LIVE con sus defaults",
           "verdict=%s warnings=%s" % (res["results"][0]["verdict"], res["warnings"][:1]),
           res["results"][0]["verdict"] == "PASS")


# T14: check.py con price_times=None considera fresco cualquier precio (API pura).
def t14():
    if check is None:
        report("T14", "el check.py heredado no acepta precios sin fecha",
               "ruta activa retirada; solo existe el archivo histórico deshabilitado", False)
        return
    orders = [{"symbol": "AAA", "side": "buy", "qty": "1", "type": "market", "time_in_force": "day",
               "order_class": "bracket", "take_profit_limit_price": "12", "stop_loss_stop_price": "9.5",
               "plan": {"entry": 10, "stop": 9.5, "target": 12}}]
    now = check.parse_now("2026-10-19 10:15")
    res = check.check(orders, {"budget": 200}, None, {"AAA": 10.0}, None, None, now, None)
    report("T14", "check() sin price_times trata cualquier precio como fresco (fail-open en la API pura)",
           "verdict=%s" % res["results"][0]["verdict"], res["results"][0]["verdict"] == "PASS")


# T15: SQLiteReservationStore (trader-risk) bajo concurrencia de procesos ligeros (hilos/conexiones independientes).
def t15():
    path = os.path.join(tempfile.mkdtemp(dir=TMP), "store.sqlite3")
    tr_res.SQLiteReservationStore(path)
    pf = tr_res.PortfolioSnapshot(tr_res.PORTFOLIO_SCHEMA, "p", "acct", NOW, True, 200.0, 0.0, 2.0,
                                  (), (), tr_res.collection_hash(()), tr_res.collection_hash(()), 0.0, 0.0)
    outcomes = []

    def worker(i):
        st = tr_res.SQLiteReservationStore(path, timeout_seconds=20)
        r = tr_res.ReservationRequest(tr_res.RESERVATION_SCHEMA, "r%d" % i, tr_res.RESEARCH_ONLY, "p", "x", "PASS_RESEARCH",
                                      "y%d" % i, 0.6, 10.0, NOW, NOW + datetime.timedelta(minutes=5))
        gw = tr_res.gateway
        snapshot = gw.RiskSnapshot(
            gw.SCHEMA_VERSION, "p", gw.RESEARCH_ONLY, NOW, "TEST", "LONG", 10, 9.5, 11,
            gw.QuoteSnapshot("TEST", 9.99, 10, NOW, NOW, "fixture"), True, True, True)
        r = r._replace(snapshot=snapshot)
        r = r._replace(decision_hash=tr_res.decision_digest(r))
        try:
            outcomes.append(st.reserve(pf, r, NOW).outcome.value)
        except Exception as exc:  # noqa
            outcomes.append(type(exc).__name__)
    ths = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    reserved = outcomes.count("RESERVED_RESEARCH")
    if reserved < 3 or len(outcomes) != 12 or set(outcomes) - {"NO_TRADE", "RESERVED_RESEARCH"}:
        raise AssertionError("T15 missing positive control or worker error: %r" % outcomes)
    report("T15", "SQLiteReservationStore: 12 reservas concurrentes de 0,6 con límite 2,0 nunca superan el límite (se espera REFUTA)",
           "reservadas=%d (máx. teórico 3) resultados=%s" % (reserved, sorted(set(outcomes))), reserved > 3)


# T16: risk ledger: día = fecha UTC del as_of, no sesión de Nueva York.
def t16():
    conn = ledger.connect(os.path.join(tempfile.mkdtemp(dir=TMP), "risk.sqlite3"))
    ledger.record_settlement(conn, "a" * 64, "2026-12-01", -300, NOW)
    late = datetime.datetime(2026, 12, 2, 0, 30, tzinfo=UTC)  # 19:30 NY del 1-dic
    st = ledger.state(conn, late)
    report("T16", "A las 19:30 NY (00:30 UTC) el stop diario ya se 'resetea' porque el día se calcula en UTC",
           "daily_loss=%s allowed=%s" % (st.daily_loss_minor, st.execution_allowed), st.daily_loss_minor == 0)


if __name__ == "__main__":
    for fn in (t01, t02, t03, t04, t05, t06, t07, t08, t09, t10, t11, t12, t13, t14, t15, t16):
        try:
            fn()
        except Exception as exc:  # noqa
            report(fn.__name__.upper(), "error de ejecución", "%s: %s" % (type(exc).__name__, exc), False)
    with open(os.path.join(TMP, "E06_risk_bypass_stress.json"), "w", encoding="utf-8") as out:
        json.dump(RESULTS, out, ensure_ascii=False, indent=2)
    print("\nResumen:", {r["id"]: r["verdict"] for r in RESULTS})
