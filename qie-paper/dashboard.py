#!/usr/bin/env python3
"""Local-only, secret-free QIE paper operator dashboard."""

import base64
import binascii
import json
import os
import re
import sqlite3
import threading
import time
import traceback
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'qie-frontend', 'dist'))
ERROR_LOG_LOCK = threading.Lock()
LOGGABLE_ROUTES = frozenset({
    "/api/status", "/api/evidence", "/api/paper", "/api/private/account",
    "/api/chart-summary", "/api/research-progress", "/api/quotes", "/api/chart",
    "/api/bars", "/api/audit",
})


def _record_http_error(path, error, log_path):
    if not log_path:
        return
    route = urlsplit(path).path
    frames = traceback.extract_tb(error.__traceback__)
    origin = frames[-1] if frames else None
    entry = {"at": datetime.now(timezone.utc).isoformat(),
             "route": route if route in LOGGABLE_ROUTES else "/other",
             "error_type": type(error).__name__,
             "site": ("%s:%d:%s" % (os.path.basename(origin.filename),
                                    origin.lineno, origin.name)) if origin else None}
    try:
        with ERROR_LOG_LOCK:
            with open(log_path, "a", encoding="utf-8") as output:
                output.write(json.dumps(entry, sort_keys=True) + "\n")
                output.flush()
                os.fsync(output.fileno())
    except OSError:
        # A logging failure must never turn a read error into a success.
        pass


HTML = """<!doctype html><html lang='es'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>QIE · Operator Console</title><style>
:root{color-scheme:dark;--bg:#080b13;--panel:#111724;--panel2:#161e2e;--line:#243047;--text:#eef3fb;--muted:#91a0b8;--cyan:#67e8f9;--green:#57e39a;--amber:#f6c85f;--red:#ff6b7a;--blue:#8ca8ff;--shadow:0 20px 60px #0005}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 15% -10%,#142c45 0,#080b13 42%),var(--bg);color:var(--text);font:14px/1.45 Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;letter-spacing:.01em}
main{max-width:1440px;margin:auto;padding:28px 32px 48px}.topbar{display:flex;align-items:center;justify-content:space-between;gap:24px;margin-bottom:28px}.brand{display:flex;align-items:center;gap:14px}.mark{width:40px;height:40px;border-radius:13px;background:linear-gradient(135deg,var(--cyan),#6877ff);display:grid;place-items:center;color:#07101d;font-weight:900;font-size:18px;box-shadow:0 8px 26px #67e8f933}.brand h1{font-size:20px;letter-spacing:.12em;margin:0}.brand p{margin:3px 0 0;color:var(--muted);font-size:12px}.live{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:12px}.dot{width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 0 5px #57e39a18}.layout{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(320px,.85fr);gap:18px}.stack{display:grid;gap:18px}.panel{background:linear-gradient(145deg,#131b2b,#0f1522);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);overflow:hidden}.panel-body{padding:22px}.eyebrow{color:var(--cyan);font-size:11px;font-weight:800;letter-spacing:.13em;text-transform:uppercase}.hero{padding:26px;min-height:235px;display:flex;flex-direction:column;justify-content:space-between;background:linear-gradient(130deg,#142c40,#111827 58%,#131a2a)}.hero h2{font-size:30px;line-height:1.05;margin:10px 0 8px;max-width:620px}.hero p{color:var(--muted);margin:0;max-width:650px}.hero-foot{display:flex;align-items:center;gap:12px;margin-top:24px}.badge{display:inline-flex;align-items:center;gap:7px;border-radius:999px;padding:7px 11px;font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase}.badge.warn{color:#33260b;background:#f6c85f1c;border:1px solid #f6c85f55}.badge.ok{color:#071b13;background:#57e39a;border:1px solid #57e39a}.badge.bad{color:#2a0710;background:#ff6b7a;border:1px solid #ff6b7a}.meta{color:var(--muted);font-size:12px}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}.metric{padding:20px}.metric h3{margin:0;color:var(--muted);font-size:12px;font-weight:600}.metric .value{font-size:28px;font-weight:750;margin:12px 0 4px;letter-spacing:-.03em}.metric small{color:var(--muted);font-size:12px}.accent{color:var(--cyan)}.risk-row{display:flex;justify-content:space-between;margin:9px 0;color:var(--muted);font-size:12px}.risk-row strong{color:var(--text);font-weight:650}.meter{height:7px;background:#243047;border-radius:99px;overflow:hidden;margin-top:14px}.meter span{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--cyan),var(--green));transition:width .4s ease}.section-head{display:flex;align-items:center;justify-content:space-between;padding:20px 22px 14px;border-bottom:1px solid var(--line)}.section-head h2{font-size:15px;margin:0}.section-head span{font-size:11px;color:var(--muted)}.gate-list{display:grid;grid-template-columns:1fr 1fr}.gate{padding:16px 20px;border-bottom:1px solid var(--line);display:flex;gap:12px;align-items:flex-start}.gate:nth-child(odd){border-right:1px solid var(--line)}.gate-icon{width:25px;height:25px;border-radius:8px;display:grid;place-items:center;font-size:12px;font-weight:900;flex:0 0 auto}.gate-icon.ok{background:#57e39a1c;color:var(--green)}.gate-icon.block{background:#ff6b7a1c;color:var(--red)}.gate-title{font-size:12px;font-weight:700}.gate-desc{color:var(--muted);font-size:11px;margin-top:3px}.blockers{display:flex;flex-wrap:wrap;gap:8px}.blocker{border:1px solid #ff6b7a42;background:#ff6b7a0d;color:#ffadba;border-radius:10px;padding:9px 11px;font-size:12px}.next{display:grid;gap:11px}.next-item{display:flex;gap:12px;align-items:flex-start;padding:12px;border-radius:12px;background:#0b111d;border:1px solid #1e2b40}.step{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;background:#243552;color:var(--cyan);font-size:11px;font-weight:800}.next-item strong{display:block;font-size:12px}.next-item p{margin:3px 0 0;color:var(--muted);font-size:11px}.orders{overflow:auto}.orders table{width:100%;border-collapse:collapse;min-width:650px}.orders th,.orders td{text-align:left;padding:13px 20px;border-bottom:1px solid var(--line);font-size:12px}.orders th{color:var(--muted);font-size:10px;letter-spacing:.09em;text-transform:uppercase;font-weight:700}.empty{text-align:center;color:var(--muted);padding:30px!important}.data-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.kv{background:#0b111d;border:1px solid #1e2b40;border-radius:12px;padding:13px}.kv label{display:block;color:var(--muted);font-size:11px;margin-bottom:5px}.kv strong{font-size:15px}.footer{margin-top:22px;color:var(--muted);font-size:11px;display:flex;justify-content:space-between;gap:16px}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}@media(max-width:980px){main{padding:20px}.layout{grid-template-columns:1fr}.metrics{grid-template-columns:1fr 1fr}.hero h2{font-size:26px}}@media(max-width:560px){main{padding:14px}.topbar{align-items:flex-start}.live{font-size:10px}.metrics{grid-template-columns:1fr}.gate-list{grid-template-columns:1fr}.gate:nth-child(odd){border-right:0}.hero{padding:20px}.hero h2{font-size:23px}.footer{display:block}.footer span{display:block;margin-top:6px}}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
</style></head><body><main><header class='topbar'><div class='brand'><div class='mark'>Q</div><div><h1>QUANT INTELLIGENCE ENGINE</h1><p>Operator console · paper environment</p></div></div><div class='live'><span class='dot' aria-hidden='true'></span><span id='updated'>Conectando…</span></div></header><div id='root' aria-live='polite'></div><footer class='footer'><span>RESEARCH FIRST · PAPER ONLY · LIVE DISABLED</span><span>Vista de solo lectura · Las credenciales nunca se muestran</span></footer></main>
<script>const e=s=>String(s??'N/D').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));const money=v=>'€ '+(Number(v||0)/100).toFixed(2);const pct=(v,max)=>Math.max(0,Math.min(100,(Number(v||0)/Math.max(1,Number(max||1)))*100));
const gateMeta={credentials_ready:['Credenciales','Alpaca Paper almacenado localmente'],dataset_ready:['Dataset elegible','Datos congelados y verificables'],strategy_certified:['Certificación cuantitativa','Walk-forward y holdout aprobados'],stream_ready:['Stream de mercado','Feed IEX activo y saludable'],preflight_ready:['Preflight broker','Cuenta, reloj y posiciones verificadas'],owner_authorized:['Autorización propietaria','Permiso condicionado vigente']};
const blockerMeta={dataset_ready:'Dataset certificado pendiente',preflight_ready:'Preflight final pendiente',strategy_certified:'Gate cuantitativo pendiente',stream_ready:'Stream activo requerido',fx_ready:'FX EUR/USD vencido o ausente'};
function badge(ok){return `<span class='badge ${ok?'ok':'bad'}'><span aria-hidden='true'>${ok?'✓':'!'}</span>${ok?'Listo':'Bloqueado'}</span>`}
function gateRows(gates){return Object.entries(gates||{}).map(([k,v])=>{let m=gateMeta[k]||[k,k];return `<div class='gate'><div class='gate-icon ${v?'ok':'block'}' aria-label='${v?'Superado':'Bloqueado'}'>${v?'✓':'!'}</div><div><div class='gate-title'>${e(m[0])}</div><div class='gate-desc'>${e(v?'Superado · '+m[1]:m[1])}</div></div></div>`}).join('')}
function nextSteps(d){let b=d.blockers||[];if(!b.length)return `<div class='next-item'><div class='step'>✓</div><div><strong>Todos los gates operativos están listos</strong><p>La recomendación concreta aún debe generar su permiso antes de cualquier envío.</p></div></div>`;return b.slice(0,4).map((x,i)=>`<div class='next-item'><div class='step'>${i+1}</div><div><strong>${e(blockerMeta[x]||x)}</strong><p>${x==='dataset_ready'?'Completar disponibilidad empírica y congelar el dataset.':x==='strategy_certified'?'Ejecutar replay, bootstrap, costes estresados y holdout.':x==='stream_ready'?'Arrancar una sesión autenticada antes del preflight.':'Repetir las comprobaciones GET inmediatamente antes de operar.'}</p></div></div>`).join('')}
async function refresh(){try{let r=await fetch('/api/status',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);let d=await r.json();let risk=d.risk||{},limits=d.limits||{},data=d.data||{},states=(d.oms&&d.oms.states)||[];let ready=d.readiness==='READY';let equity=Number(risk.equity_minor||0),capital=Number(limits.capital_minor||20000);let rows=states.length?states.map(x=>`<tr><td><strong>${e(x.symbol)}</strong></td><td>${e(x.status)}</td><td>${e(x.filled_quantity)}</td><td>${e(x.bracket_status)}</td><td>${e(x.intent_id)}</td></tr>`).join(''):`<tr><td colspan='5' class='empty'>Aún no hay órdenes en el blotter de QIE</td></tr>`;let blockerHtml=(d.blockers||[]).length?(d.blockers||[]).map(x=>`<span class='blocker'>${e(blockerMeta[x]||x)}</span>`).join(''):`<span class='badge ok'>Sin bloqueos</span>`;
document.getElementById('root').innerHTML=`<div class='layout'><div class='stack'><section class='panel hero'><div><div class='eyebrow'>Estado de control</div><h2>${e(ready?'Sistema listo para paper':'Paper bloqueado con seguridad')}</h2><p>${e(ready?'Todos los gates previos están superados. La siguiente acción requiere una recomendación y permiso exactos.':'QIE está observando y protegiendo el capital. No se enviará ninguna orden mientras falte evidencia.')}</p></div><div class='hero-foot'>${badge(ready)}<span class='meta'>${e(d.mode)}</span></div></section><div class='metrics'><section class='panel metric'><h3>Capital interno</h3><div class='value accent'>${money(equity)}</div><small>de ${money(capital)} asignados</small><div class='meter'><span style='width:${pct(equity,capital)}%'></span></div></section><section class='panel metric'><h3>Riesgo diario</h3><div class='value'>${money(risk.daily_loss_minor)}</div><small>límite ${money(limits.daily_loss_minor)}</small><div class='meter'><span style='width:${pct(risk.daily_loss_minor,limits.daily_loss_minor)}%;background:linear-gradient(90deg,var(--green),var(--amber))'></span></div></section><section class='panel metric'><h3>Sesiones paper</h3><div class='value'>${e(data.paper_sessions||0)}</div><small>${e(data.paper_sessions_remaining||60)} restantes para revisión</small><div class='meter'><span style='width:${pct(data.paper_sessions,60)}%'></span></div></section></div><section class='panel'><div class='section-head'><h2>Gates de autorización</h2><span>${Object.values(d.gates||{}).filter(Boolean).length}/${Object.keys(d.gates||{}).length} superados</span></div><div class='gate-list'>${gateRows(d.gates)}</div></section><section class='panel'><div class='section-head'><h2>Blotter de órdenes</h2><span>${e((d.oms&&d.oms.intent_count)||0)} intents</span></div><div class='orders'><table><thead><tr><th>Símbolo</th><th>Estado</th><th>Fill</th><th>Protección</th><th>Intent ID</th></tr></thead><tbody>${rows}</tbody></table></div></section></div><aside class='stack'><section class='panel panel-body'><div class='eyebrow'>Siguiente acción</div><h2 style='margin:8px 0 16px;font-size:20px'>Camino a paper</h2><div class='next'>${nextSteps(d)}</div></section><section class='panel panel-body'><div class='eyebrow'>Bloqueos activos</div><h2 style='margin:8px 0 16px;font-size:20px'>Qué falta ahora</h2><div class='blockers'>${blockerHtml}</div></section><section class='panel panel-body'><div class='eyebrow'>Riesgo protegido</div><div class='data-grid' style='margin-top:14px'><div class='kv'><label>Riesgo abierto</label><strong>${money(risk.open_risk_minor||0)} / ${money(limits.open_risk_minor)}</strong></div><div class='kv'><label>Exposición bruta</label><strong>${money(risk.gross_exposure_minor||0)} / ${money(limits.gross_exposure_minor)}</strong></div><div class='kv'><label>Drawdown</label><strong>${money(risk.drawdown_minor||0)}</strong></div><div class='kv'><label>Kill switch</label><strong class='${risk.kill_switch?'bad':'ok'}'>${risk.kill_switch?'ACTIVO':'Inactivo'}</strong></div></div></section><section class='panel panel-body'><div class='eyebrow'>Telemetría</div><div class='data-grid' style='margin-top:14px'><div class='kv'><label>Eventos auditados</label><strong>${e(data.audit_events||0)}</strong></div><div class='kv'><label>Órdenes desconocidas</label><strong>${e((d.oms&&d.oms.unknown_submission_count)||0)}</strong></div><div class='kv'><label>Problemas bracket</label><strong>${e((d.oms&&d.oms.bracket_issue_count)||0)}</strong></div><div class='kv'><label>Última lectura</label><strong id='readAt'>Ahora</strong></div></div></section></aside></div>`;document.getElementById('updated').textContent='Actualizado '+new Date().toLocaleTimeString('es-ES');document.getElementById('readAt').textContent=new Date().toLocaleTimeString('es-ES')}catch(err){document.getElementById('updated').textContent='Sin conexión';document.getElementById('root').innerHTML=`<section class='panel panel-body'><span class='badge bad'>Sin conexión</span><h2>No se pudo leer el estado de QIE</h2><p class='meta'>${e(err.message)} · Reintentando automáticamente.</p></section>`}}
refresh();setInterval(refresh,5000)</script></body></html>""".encode("utf-8")


FORBIDDEN_KEYS = ("secret", "password", "api_key", "credential", "authorization", "token")
# These are boolean readiness gates, not credential material. They are safe to
# render because the dashboard never includes the underlying secret values.
SAFE_STATUS_KEYS = {"credentials_ready", "owner_authorized", "paper_authorized"}


def _safe(value, path="root"):
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            key_text = str(key).lower()
            if key_text not in SAFE_STATUS_KEYS and any(
                    part in key_text for part in FORBIDDEN_KEYS):
                raise ValueError("secret-like dashboard field at %s.%s" % (path, key))
            result[str(key)] = _safe(child, "%s.%s" % (path, key))
        return result
    if isinstance(value, (list, tuple)):
        return [_safe(child, path) for child in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError("unsupported dashboard value")


def handler(state_provider, evidence_provider=None, bars_provider=None,
            audit_provider=None, paper_provider=None, chart_provider=None,
            chart_summary_provider=None, research_provider=None,
            private_provider=None, private_auth=None, error_log_path=None,
            quote_provider=None, public_host=None):
    if not callable(state_provider):
        raise ValueError("dashboard state provider is required")
    if public_host is not None and (not isinstance(public_host, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,251}[A-Za-z0-9]", public_host)
            or "." not in public_host):
        raise ValueError("QIE public host must be an explicit DNS name")

    budget = RequestBudget()

    class DashboardHandler(BaseHTTPRequestHandler):
        timeout = 5

        def do_GET(self):
            port = self.server.server_port
            accepted_hosts = {f"127.0.0.1:{port}", f"localhost:{port}",
                              f"[::1]:{port}"}
            if public_host is not None:
                accepted_hosts.update({public_host.lower(), public_host.lower() + ":443"})
            values = self.headers.get_all("Host", [])
            if len(values) != 1 or values[0].lower() not in accepted_hosts:
                self._send(421, "application/json", b'{"error":"host_not_allowed"}')
                return
            if not budget.take():
                self._send(429, "application/json", b'{"error":"rate_limited"}')
                return
            headers = self.headers.get_all("Authorization", [])
            auth = headers[0] if len(headers) == 1 else ""
            candidate = None
            if auth.startswith("Basic ") and len(auth) < 512:
                try:
                    raw = base64.b64decode(auth[6:], validate=True).decode("ascii")
                    username, candidate = raw.split(":", 1)
                    if username != "qie":
                        candidate = None
                except (binascii.Error, UnicodeError, ValueError):
                    candidate = None
            try:
                allowed = bool(candidate) and callable(private_auth) and private_auth(candidate) is True
            except Exception:
                allowed = False
            if not allowed:
                self._send(401, "application/json", b'{"error":"operator_access_required"}')
                return
            try:
                self._route_get()
            except Exception as exc:
                _record_http_error(self.path, exc, error_log_path)
                if getattr(self, "_response_started", False):
                    raise
                self._send(500, "application/json", b'{"error":"internal_read_error"}')

        def _route_get(self):
            if self.path in {"/", "/app", "/app/"}:
                index = os.path.join(FRONTEND_DIR, "index.html")
                if os.path.isfile(index):
                    with open(index, "rb") as source:
                        self._send(200, "text/html; charset=utf-8", source.read())
                else:
                    self._send(200, "text/html; charset=utf-8", HTML, legacy=True)
            elif self.path.startswith("/app/assets/"):
                name = self.path[len("/app/assets/"):]
                if (not name or "/" in name or "\\" in name or ".." in name
                        or not name.startswith("index-")
                        or not name.endswith((".js", ".css"))):
                    self._send(404, "application/json", b'{"error":"not_found"}')
                    return
                asset = os.path.join(FRONTEND_DIR, "assets", name)
                if not os.path.isfile(asset):
                    self._send(404, "application/json", b'{"error":"not_found"}')
                    return
                with open(asset, "rb") as source:
                    content = source.read()
                kind = "text/javascript; charset=utf-8" if name.endswith(".js") else "text/css; charset=utf-8"
                self._send(200, kind, content)
            elif self.path == "/api/status":
                payload = json.dumps(_safe(state_provider()), sort_keys=True).encode("utf-8")
                self._send(200, "application/json", payload)
            elif self.path == "/api/evidence" and evidence_provider is not None:
                payload = json.dumps(_safe(evidence_provider()), sort_keys=True).encode("utf-8")
                self._send(200, "application/json", payload)
            elif self.path == "/api/paper" and paper_provider is not None:
                payload = json.dumps(_safe(paper_provider()), sort_keys=True).encode("utf-8")
                self._send(200, "application/json", payload)
            elif self.path == "/api/private/account" and private_provider is not None:
                candidate = self.headers.get("X-QIE-Operator-Token", "")
                if private_auth is None or not private_auth(candidate):
                    self._send(401, "application/json", b'{"error":"operator_access_required"}')
                    return
                try:
                    payload = json.dumps(_safe(private_provider())).encode("utf-8")
                except Exception:
                    self._send(503, "application/json", b'{"error":"private_read_unavailable"}')
                    return
                self._send(200, "application/json", payload)
            elif self.path == "/api/chart-summary" and chart_summary_provider is not None:
                try:
                    payload = json.dumps(_safe(chart_summary_provider())).encode("utf-8")
                except (ValueError, OSError):
                    self._send(503, "application/json", b'{"error":"chart_unavailable"}')
                    return
                self._send(200, "application/json", payload)
            elif self.path == "/api/research-progress" and research_provider is not None:
                try:
                    payload = json.dumps(_safe(research_provider())).encode("utf-8")
                except (ValueError, sqlite3.DatabaseError, OSError):
                    self._send(503, "application/json", b'{"error":"research_unavailable"}')
                    return
                self._send(200, "application/json", payload)
            elif self.path == "/api/quotes" and quote_provider is not None:
                candidate = self.headers.get("X-QIE-Operator-Token", "")
                if private_auth is None or not private_auth(candidate):
                    self._send(401, "application/json", b'{"error":"operator_access_required"}')
                    return
                try:
                    payload = json.dumps(_safe(quote_provider())).encode("utf-8")
                except (ValueError, OSError):
                    self._send(503, "application/json", b'{"error":"quotes_unavailable"}')
                    return
                self._send(200, "application/json", payload)
            elif self.path.startswith("/api/chart?") and chart_provider is not None:
                query = parse_qs(urlsplit(self.path).query)
                if (set(query) != {"symbol", "timeframe"}
                        or any(len(values) != 1 for values in query.values())):
                    self._send(400, "application/json", b'{"error":"invalid_query"}')
                    return
                try:
                    payload = json.dumps(_safe(chart_provider(
                        query["symbol"][0], query["timeframe"][0]))).encode("utf-8")
                except (ValueError, OSError) as exc:
                    status = 400 if str(exc) == "invalid chart request" else 503
                    self._send(status, "application/json", b'{"error":"invalid_query"}'
                               if status == 400 else b'{"error":"chart_unavailable"}')
                    return
                self._send(200, "application/json", payload)
            elif self.path.startswith("/api/bars?") and bars_provider is not None:
                query = parse_qs(urlsplit(self.path).query)
                if set(query) != {"symbol"} or len(query["symbol"]) != 1:
                    self._send(400, "application/json", b'{"error":"invalid_query"}')
                    return
                try:
                    payload = json.dumps(_safe(bars_provider(query["symbol"][0]))).encode("utf-8")
                except (ValueError, sqlite3.DatabaseError, OSError) as exc:
                    status = 400 if isinstance(exc, ValueError) and str(exc) == "invalid bar request" else 503
                    self._send(status, "application/json", b'{"error":"bars_unavailable"}' if status == 503 else b'{"error":"invalid_query"}')
                    return
                self._send(200, "application/json", payload)
            elif (self.path == "/api/audit" or self.path.startswith("/api/audit?")) and audit_provider is not None:
                query = parse_qs(urlsplit(self.path).query)
                if set(query) - {"before"} or len(query.get("before", [])) > 1:
                    self._send(400, "application/json", b'{"error":"invalid_query"}')
                    return
                try:
                    before = int(query["before"][0]) if "before" in query else None
                except ValueError:
                    self._send(400, "application/json", b'{"error":"invalid_query"}')
                    return
                try:
                    payload = json.dumps(_safe(audit_provider(before))).encode("utf-8")
                except (ValueError, sqlite3.DatabaseError, OSError) as exc:
                    status = 400 if isinstance(exc, ValueError) and str(exc) == "invalid audit request" else 503
                    self._send(status, "application/json", b'{"error":"audit_unavailable"}' if status == 503 else b'{"error":"invalid_query"}')
                    return
                self._send(200, "application/json", payload)
            else:
                self._send(404, "application/json", b'{"error":"not_found"}')

        def _send(self, status, content_type, body, legacy=False):
            self._response_started = True
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if status == 429:
                self.send_header("Retry-After", "1")
            if status == 401:
                self.send_header("WWW-Authenticate", 'Basic realm="QIE Operator", charset="UTF-8"')
            csp = ("default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                   "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            if legacy:
                csp = "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'"
            self.send_header("Content-Security-Policy", csp)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                # Chart navigation cancels obsolete GETs; this is a client close.
                return

        def log_message(self, unused_format, *unused_args):
            return None

    return DashboardHandler


class RequestBudget:
    """One bounded bucket per panel, independent of spoofable forwarded headers."""

    def __init__(self, burst=120, rate=30, clock=time.monotonic):
        self.lock = threading.Lock()
        self.tokens = self.burst = burst
        self.rate = rate
        self.clock = clock
        self.last = clock()

    def take(self):
        with self.lock:
            now = self.clock()
            self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)
            self.last = now
            if self.tokens < 1:
                return False
            self.tokens -= 1
            return True


class PanelServer(ThreadingHTTPServer):
    def __init__(self, *args):
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(*args)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def create_server(state_provider, host="127.0.0.1", port=48765, evidence_provider=None,
                  bars_provider=None, audit_provider=None, paper_provider=None,
                  chart_provider=None, chart_summary_provider=None,
                  research_provider=None, private_provider=None, private_auth=None,
                  error_log_path=None, quote_provider=None, public_host=None):
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("QIE dashboard may bind only to loopback")
    return PanelServer((host, port), handler(
        state_provider, evidence_provider, bars_provider, audit_provider,
        paper_provider, chart_provider, chart_summary_provider,
        research_provider, private_provider, private_auth, error_log_path,
        quote_provider, public_host,
    ))


def serve(state_provider, host="127.0.0.1", port=48765, evidence_provider=None,
          bars_provider=None, audit_provider=None, paper_provider=None,
          chart_provider=None, chart_summary_provider=None,
          research_provider=None, private_provider=None, private_auth=None,
          error_log_path=None, quote_provider=None, public_host=None):
    server = create_server(
        state_provider, host, port, evidence_provider, bars_provider, audit_provider,
        paper_provider, chart_provider, chart_summary_provider,
        research_provider, private_provider, private_auth, error_log_path,
        quote_provider, public_host)
    server.serve_forever()
