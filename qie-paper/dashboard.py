#!/usr/bin/env python3
"""Local-only, secret-free QIE paper operator dashboard."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer


HTML = b"""<!doctype html><html lang='es'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>QIE Paper Console</title><style>
body{font-family:system-ui;background:#0b1020;color:#e8ecf5;margin:0;padding:24px}
main{max-width:1280px;margin:auto}h1{margin:0 0 6px}.muted{color:#9eabc7}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:22px}
.card{background:#151d32;border:1px solid #293554;border-radius:12px;padding:16px;overflow:auto}
.wide{grid-column:1/-1}.ok{color:#54d99b}.bad{color:#ff7373}.warn{color:#ffd166}
.pill{display:inline-block;padding:4px 9px;border-radius:999px;background:#24304d;margin:3px;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px;border-bottom:1px solid #293554}
.meter{height:12px;background:#28324a;border-radius:8px;overflow:hidden}.meter span{display:block;height:100%;background:#54d99b}
pre{white-space:pre-wrap;word-break:break-word;margin:0}
</style></head><body><main><h1>QIE Paper Console</h1>
<div class='muted'>Vista local read-only. Nunca muestra credenciales.</div><div id='root' class='grid'></div>
<script>const e=s=>String(s).replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));
const money=v=>'EUR '+(Number(v||0)/100).toFixed(2);const yes=v=>`<span class='pill ${v?'ok':'bad'}'>${v?'OK':'BLOCK'}</span>`;
async function refresh(){let r=await fetch('/api/status',{cache:'no-store'});let d=await r.json();let states=(d.oms&&d.oms.states)||[];
let rows=states.length?states.map(x=>`<tr><td>${e(x.symbol)}</td><td>${e(x.status)}</td><td>${e(x.filled_quantity)}</td><td>${e(x.bracket_status)}</td><td>${e(x.intent_id)}</td></tr>`).join(''):`<tr><td colspan='5' class='muted'>Sin ordenes QIE</td></tr>`;
let gates=Object.entries(d.gates||{}).map(([k,v])=>`<div>${yes(v)} ${e(k)}</div>`).join('');let equity=Number(d.risk.equity_minor||0),capital=Number((d.limits||{}).capital_minor||20000),pct=Math.max(0,Math.min(100,equity/capital*100));
let blockers=(d.blockers||[]).length?(d.blockers||[]).map(x=>`<span class='pill bad'>${e(x)}</span>`).join(''):`<span class='pill ok'>Sin bloqueos</span>`;
document.getElementById('root').innerHTML=`<section class='card'><h2>Modo</h2><div class='${d.readiness==='READY'?'ok':'warn'}'>${e(d.mode)}</div><h3>${e(d.readiness)}</h3></section>
<section class='card'><h2>Capital interno</h2><strong>${money(equity)}</strong><div class='meter'><span style='width:${pct}%'></span></div><small>${pct.toFixed(1)}% de ${money(capital)}</small></section>
<section class='card'><h2>Riesgo</h2><div>Perdida diaria: ${money(d.risk.daily_loss_minor)}</div><div>Semanal: ${money(d.risk.weekly_loss_minor)}</div><div>Drawdown: ${money(d.risk.drawdown_minor)}</div><div>Kill switch: ${yes(!d.risk.kill_switch)}</div></section>
<section class='card'><h2>Gates</h2>${gates}</section><section class='card wide'><h2>Bloqueos</h2>${blockers}</section>
<section class='card wide'><h2>Blotter de ordenes y brackets</h2><table><thead><tr><th>Simbolo</th><th>Estado</th><th>Fill</th><th>Proteccion</th><th>Intent</th></tr></thead><tbody>${rows}</tbody></table></section>
<section class='card'><h2>Datos</h2><pre>${e(JSON.stringify(d.data,null,2))}</pre></section><section class='card'><h2>Limites</h2><pre>${e(JSON.stringify(d.limits,null,2))}</pre></section>`}
refresh();setInterval(refresh,5000)</script></main></body></html>"""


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


def handler(state_provider):
    if not callable(state_provider):
        raise ValueError("dashboard state provider is required")

    class DashboardHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self._send(200, "text/html; charset=utf-8", HTML)
            elif self.path == "/api/status":
                payload = json.dumps(_safe(state_provider()), sort_keys=True).encode("utf-8")
                self._send(200, "application/json", payload)
            else:
                self._send(404, "application/json", b'{"error":"not_found"}')

        def _send(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, unused_format, *unused_args):
            return None

    return DashboardHandler


def serve(state_provider, host="127.0.0.1", port=8765):
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("QIE dashboard may bind only to loopback")
    server = HTTPServer((host, port), handler(state_provider))
    server.serve_forever()
