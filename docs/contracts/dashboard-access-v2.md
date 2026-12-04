# Acceso al panel QIE

Estado: defensa local parcial; no implica que Cloudflare Access o un túnel
independiente estén configurados.

- El servidor solo escucha en loopback. `Host` debe ser `127.0.0.1:<port>`,
  `localhost:<port>`, `[::1]:<port>` o el hostname QIE explícito de
  `QIE_PANEL_HOST` (con puerto TLS 443 opcional). Otro valor obtiene HTTP 421.
- Toda página, asset y ruta `/api/*` exige HTTP Basic con usuario `qie` y el
  token local DPAPI de operador. El token no se incluye en el HTML ni en la URL.
  El navegador almacena las credenciales de Basic según sus reglas de sesión.
- `/api/private/account` y `/api/quotes` conservan además el segundo header
  `X-QIE-Operator-Token` que solicita el frontend actual; se retirará junto con
  ese flujo UI en una refactorización posterior.
- `start-local.ps1` consulta el token en el equipo para su health check y no
  lo imprime. La autenticación del panel no concede permiso para una orden.

Pendiente: comprobar con la configuración externa real que el hostname QIE está
protegido por Cloudflare Access, separar cualquier servicio de KOGNIT, limitar
concurrencia/solicitudes y verificar la experiencia del navegador remoto.
