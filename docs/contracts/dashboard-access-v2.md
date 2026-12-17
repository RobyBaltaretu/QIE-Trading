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

El origen local por defecto usa 48765. No se actualizan tareas programadas existentes
ni se inicia un tunel. Se admiten hasta 16 conexiones activas, con timeout de lectura
de 5 s. Se cierran las conexiones excedentes. Cada panel permite una rafaga de 120 GET
y repone 30 por segundo con reloj monotonico. Al agotarse devuelve 429 y Retry-After 1.

Pendiente verificar el hostname QIE, Cloudflare Access y el navegador remoto antes de publicar.
