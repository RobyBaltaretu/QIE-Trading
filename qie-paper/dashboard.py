#!/usr/bin/env python3
"""Local-only, secret-free QIE paper operator dashboard."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


HTML = b"""<!doctype html><html lang='es'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>QIE Paper Console</title><style>
body{font-family:system-ui;background:#0b1020;color:#e8ecf5;margin:0;padding:24px}
main{max-width:1100px;margin:auto}h1{margin:0 0 6px}.muted{color:#9eabc7}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:22px}
.card{background:#151d32;border:1px solid #293554;border-radius:12px;padding:16px}
.ok{color:#54d99b}.bad{color:#ff7373}pre{white-space:pre-wrap;word-break:break-word}
</style></head><body><main><h1>QIE Paper Console</h1>
<div class='muted'>Vista local, read-only y sin credenciales</div><div id='root' class='grid'></div>
<script>async function refresh(){let r=await fetch('/api/status',{cache:'no-store'});let d=await r.json();
let cards=[['Modo',d.mode],['Readiness',d.readiness],['Risk',JSON.stringify(d.risk,null,2)],
['OMS',JSON.stringify(d.oms,null,2)],['Datos',JSON.stringify(d.data,null,2)],
['Bloqueos',JSON.stringify(d.blockers,null,2)]];
document.getElementById('root').innerHTML=cards.map(x=>`<section class='card'><h2>${x[0]}</h2><pre>${escapeHtml(String(x[1]))}</pre></section>`).join('')}
function escapeHtml(s){return s.replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]))}
refresh();setInterval(refresh,5000)</script></main></body></html>"""


FORBIDDEN_KEYS = ("secret", "password", "api_key", "credential", "authorization", "token")


def _safe(value, path="root"):
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            if any(part in str(key).lower() for part in FORBIDDEN_KEYS):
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
    server = ThreadingHTTPServer((host, port), handler(state_provider))
    server.serve_forever()
