# 11 — Seguridad, SRE y Quality Assurance (Experto 09)

Commit auditado: `0c8ad5b` (main, 2026-12-03). IDs QIE-AUD-900…914. Hallazgos completos (los 25 campos) en `_work/findings-E09.json`; este informe resume y razona.

## 1. Veredicto

**La separación paper/live del código QIE es sólida; la seguridad operativa no lo es.** Ninguna combinación de configuración, variables de entorno o fallos probada habilita el endpoint live desde `qie-paper` (FI-01): la URL está fijada como literal, `execute()` compara la cadena exacta, no hay lectura de entorno en `config.py`, las redirecciones están desactivadas y `live_trading_forbidden=False` se rechaza. Hoy además **no existe ningún comando que envíe órdenes** (`paper_orchestrator.execute` no está cableado al CLI).

Pero los controles que rodean esa garantía son en buena parte nominales o frágiles:
- el panel "solo loopback" está diseñado para publicarse a través del túnel cloudflared que usaba KOGNIT, sin validar Host y sin autenticar 9 de 10 endpoints (900);
- la "autorización del propietario" es un hash sin clave de una frase pública que el propio CLI fabrica (901);
- los fallos ambiguos del POST de orden no se clasifican como desconocidos (902);
- el kill switch no puede activarse mientras el panel está en marcha (903);
- hay una ruta heredada (trader-broker + `uvx alpaca-mcp-server`) que permite operar en real cambiando una variable (905).

No hay P0 confirmado. El 900 debe **escalarse a P0** si se confirma que el hostname del túnel no tiene una aplicación de Cloudflare Access delante. Cloudflare indica que sin ella "the published application will be available to anyone on the Internet".

Ningún P1 compromete hoy dinero real. Todos deben cerrarse **antes de cablear cualquier envío paper**.

## 2. Alcance y método

- **Lectura íntegra, línea a línea:** secret_store, operator_access, paper_private, dashboard, dashboard_reads, observability, read_only_validation, process_lock, config, los 3 scripts PS1 y test_a02_safety_contract.
- **Lectura de las secciones de seguridad:** operator-console.md y sqlite-reservation-recovery.md.
- **Lectura para la inyección de fallos:** alpaca_client, execution, oms (1-380, 536-739), reservations, preflight, broker_preflight, runtime, paper_orchestrator, operator_cli, risk_ledger (parcial), recovery, trade_updates (parcial) y paper_observation (parcial).
- **Búsquedas en todo el repo:** secretos, URLs de Alpaca, subprocess/eval/exec/pickle y escrituras de ficheros.
- **Inyección de fallos aislada:** `scripts/E09_fault_injection.py`. Solo usa fakes, no toca la red y escribe en /tmp/qie-audit-E09. Tarda unos 3 s.
- **Cobertura aproximada:** `scripts/E09_line_coverage.py`, con trazado por `sys.settrace` porque `coverage` no está instalado. La suite completa dio 589 passed y 2 deseleccionados (los fallos conocidos de test_repo), en 395 s bajo trazado.
- **Fuentes externas consultadas (9):** ver `_work/sources-E09.json`.

## 3. Reconstrucción operativa (modelo de amenazas)

**Activos:**
- claves Alpaca paper (en un fichero DPAPI de ámbito usuario, `%LOCALAPPDATA%\QIE\secrets`);
- token del operador (DPAPI);
- ledgers SQLite/WAL: oms, reservations, risk, audit, performance, readiness y stream-health;
- panel HTTP en 127.0.0.1:8765;
- bundle `qie-frontend/dist`.

**Fronteras de confianza:**
1. El usuario Windows. DPAPI no protege frente a otros procesos del mismo usuario (Microsoft: lo descifra "a user with logon credentials that match"), y la entropía es una constante del código fuente.
2. La red. El panel pasa por el túnel cloudflared.
3. Alpaca. Endpoint allowlisted, TLS y sin redirecciones.
4. Agentes LLM. Los SKILL.md de trader-* y el MCP de Alpaca.

**Cadena de gates de una orden:** recomendación → reserva (BEGIN IMMEDIATE) → preflight (GETs; exige 0 órdenes abiertas y 0 posiciones) → permiso del propietario → `build_intent` → `validate_and_bind` → OMS PREPARED → SUBMITTING → POST.

Todos los "sellos" de esa cadena (permiso, `report_hash`, `row_hash` de las reservas, cadenas de eventos) son **SHA-256 sin clave**. Detectan errores accidentales, no manipulación.

## 4. Resultados de la inyección de fallos (`/tmp/qie-audit-E09/fault_injection.json`)

| ID | Escenario | Resultado | Hallazgo |
|---|---|---|---|
| FI-01 | 8 variantes de URL live/paper, objeto de configuración "duck", `live_forbidden=False`, entorno | PASS: 0 envíos; `execute` exige la cadena exacta (`validate_config` acepta el host en mayúsculas, que es el mismo host paper) | — |
| FI-02 | 11 respuestas al POST /v2/orders | **FAIL**: 500/502 HTML/504/200 no JSON lanzan AlpacaClientError; URLError e IncompleteRead lanzan excepciones crudas; todos quedan en SUBMITTING. timeout/RemoteDisconnected → SUBMISSION_UNKNOWN; 429/422 → REJECTED | 902 |
| FI-03 | Panel con intent en SUBMITTING | BLOCKED solo por casualidad (BRACKET_PROTECTION_UNVERIFIED); `unknown_submission_count=0` | 902 |
| FI-04 | Recuperación tras reinicio con 404 | Fail-closed, pero aborta en el primer intent (1 llamada para 2 intents) | 902 |
| FI-05 | Permisos | Falsificable desde el hash público. Caducado, aprobación futura, cruce entre recomendaciones y expiración manipulada → rechazados. Reutilización en el mismo OMS → rechazada. **Reutilización tras perder oms.sqlite3 → segundo POST aceptado** | 901 |
| FI-06 | PreflightReport READY fabricado sin consultar al broker | Aceptado por `validate_report` | 907 |
| FI-07 | Reserva BOUND caducada; 4 reservas concurrentes | 300 céntimos reservados frente a un límite de 200 (mitigado por el preflight). La carrera concurrente sí se serializa (2 ok, 2 rechazadas) | 909 |
| FI-08 | Manipulación/corrupción de SQLite | Borrar el último evento (KILL_SWITCH_ON) deja kill_switch=False sin error. Reescritura coherente → pérdida diaria 0. La edición ingenua se detecta. La corrupción de bytes da DatabaseError (fail-closed) | 907 |
| FI-09 | Desfase horario | Kill switch con reloj +1 h ignorado tras corregir el reloj | 906 |
| FI-10 | Dos contendientes por un lock obsoleto | **Ambos adquieren** | 908 |
| FI-11 | Kill switch con el lock del panel retenido | ProcessLockError; kill_switch=False | 903 |
| FI-12 | HTTP del panel | Host ajeno y cabeceras CF → 200. Sin ACAO (CORS cerrado). Token: ausente → 401, erróneo → 401. POST → 501. Path traversal → 404. Query inválida → 400. Bind a 0.0.0.0 rechazado | 900 |
| FI-13 | Secret store en Linux y cargas malformadas | PASS en lo esencial. En Linux falla cerrado ("Windows DPAPI is required") sin escribir ficheros. Sin fuga en repr ni en el mensaje del 401. Payload int → TypeError no controlado. Key ID "AK…" aceptado | 913 |
| FI-14 | WS caído, datos de 60 s, gap abierto, reloj del broker de 11 s, snapshot futuro, posición desconocida, envío no resuelto, host live | PASS: NOT_READY con el motivo correcto en todos | — |
| FI-15 | Fill duplicado, fuera de orden y sobre-fill | El duplicado se rechaza pero añade RECONCILE repetidos. **El sobre-fill se persiste y deja `list_states` lanzando OmsError (evento venenoso)** | 904 |

Resumen: **10 de 15 escenarios revelan un control débil; ninguno habilita live.** Ninguno incrementa el riesgo sin "autorización", pero esa autorización es falsificable por cualquier código local (901).

## 5. Hallazgos

| ID | Sev. | Estado | Título | Ubicación |
|---|---|---|---|---|
| QIE-AUD-900 | P1 (→P0 si el túnel no tiene Access) | probable | Panel publicado vía túnel cloudflared de KOGNIT, sin validación de Host ni autenticación de /api/* | start-local.ps1:1-2,31; dashboard.py:93-205,233-239 |
| QIE-AUD-901 | P1 | confirmado | Autorización del propietario falsificable, autogenerada por el CLI y reutilizable tras perder el OMS | oms.py:149-188; operator_cli.py:173,196,201,360 |
| QIE-AUD-902 | P1 | confirmado | Resultados ambiguos del POST no se marcan SUBMISSION_UNKNOWN; SUBMITTING no cuenta como no resuelto; la recuperación aborta en el primer 404 | alpaca_client.py:182-198; execution.py:75-89; runtime.py:168-170; recovery.py:18-40 |
| QIE-AUD-903 | P1 | confirmado | Kill switch imposible con el panel activo (mismo lock) | operator_cli.py:328-339,389 |
| QIE-AUD-904 | P2 | confirmado | Evento de fill incoherente persistido antes de validar deja el OMS ilegible | oms.py:337-365,415-425,689-701 |
| QIE-AUD-905 | P1 | confirmado (documental) | Ruta heredada a live: `uvx alpaca-mcp-server` sin fijar versión y `ALPACA_PAPER_TRADE` | trader-broker/SKILL.md; claude_desktop_config.example.json |
| QIE-AUD-906 | P2 | confirmado | Kill switch ignorado si occurred_at > as_of (desfase horario) | risk_ledger.py:140-153 |
| QIE-AUD-907 | P2 | confirmado | Cadenas, permisos y preflight sin HMAC ni ancla: truncado y reescritura indetectables | observability.py, risk_ledger.py, oms.py, reservations.py, preflight.py |
| QIE-AUD-908 | P2 | confirmado | TOCTOU del ProcessLock y release sin comprobar propietario | process_lock.py:35-67 |
| QIE-AUD-909 | P2 | confirmado | El agregado de reservas ignora BOUND caducadas | reservations.py:96-103 |
| QIE-AUD-910 | P2 | confirmado | Auditoría no cableada (0 escritores), sin alertas, sin backup de los ledgers de qie-paper, puerto documentado ≠ código | observability.py; docs/operations/* |
| QIE-AUD-911 | P2 | confirmado | Calidad de tests: validadores mock, A02 limitado a código heredado, 2 tests rojos, sin CI | tests/test_qie_paper_execution.py:58-66; audit-tests |
| QIE-AUD-912 | P2 | confirmado | Supply chain: dist/ sin build reproducible, sin hashes, sin CI | qie-frontend/dist, requirements-paper.txt |
| QIE-AUD-913 | P3 | confirmado | secret_store: TypeError con payload no dict; no comprueba el prefijo PK | secret_store.py:113-128 |
| QIE-AUD-914 | P3 | confirmado | PS1: stop-local mata cualquier python del puerto; `$args` reasignado; autoarranque sin health check | stop-local.ps1, start-local.ps1, install-autostart.ps1 |

### Detalle de los P1

**900. Exposición del panel y aislamiento respecto a KOGNIT.**
- `start-local.ps1` declara que el panel usa "the origin port previously used by KOGNIT" y que "cloudflared … must already be running"; al arrancar imprime "cloudflared origin compatibility".
- El bind a loopback (`create_server`) deja de ser una frontera en cuanto un demonio local reenvía tráfico público.
- `DashboardHandler` no valida Host, de modo que es vulnerable a DNS rebinding incluso sin túnel. NCC Group recomienda una allowlist de Host para servicios en loopback.
- Solo `/api/private/account` exige el token (cabecera `X-QIE-Operator-Token`, `hmac.compare_digest`, 256 bits; esa parte está bien hecha).
- Expuesto sin autenticación: estado de readiness y riesgo, blotter, evidencias, observación de la cuenta paper (estado, bloqueos, nº de órdenes y posiciones, símbolos), gráficos, barras, auditoría y progreso de investigación.
- La pila es `http.server`; Python advierte que "is not recommended for production".
- Los intentos de token son ilimitados y cada uno implica un descifrado DPAPI. Con el token correcto, cada petición hace 4 GET a Alpaca.
- Además, compartir el túnel y el puerto con KOGNIT contradice el §2 del encargo (no compartir infraestructura).
- No se pudo verificar la configuración de cloudflared ni de Access porque está fuera del repo: de ahí el estado "probable".

**901. La autorización no es autenticación.**
- `create_owner_permit` acepta cualquier llamada que conozca `recommendation_hash[:12]`.
- `approval_hash` es `sha256(reply, approved_at, expires_at)`: no interviene ningún secreto del operador ni ningún canal fuera de banda.
- `operator_cli` (dry-run) construye la frase él mismo.
- `_flags` fija `owner_authorized=True`, y el panel muestra `PAPER_AUTHORIZED_BLOCKED` sin que exista ningún permiso.
- `cancel-unfilled` usa `execution_config(True, True)`. El riesgo es bajo porque reduce exposición, pero confirma el patrón.
- No se registran nonces consumidos. La deduplicación depende de `oms.sqlite3`; si se pierde, la reserva BOUND idempotente deja pasar un segundo POST (FI-05). La página consultada de Alpaca no confirma que rechace `client_order_id` duplicados.
- Con agentes LLM en el repo (SKILL.md), OWASP LLM01 recomienda "human-in-the-loop controls for privileged operations": aquí el humano es sustituible por código.

**902. Clasificación de errores del envío.**
- Solo `TimeoutError`, `socket.timeout` y `ConnectionError` se tratan como ambiguos.
- Un 502 HTML de un proxy, un 504, un 500 o un 200 con cuerpo no JSON pueden corresponder a una orden aceptada, pero acaban en SUBMITTING con una excepción genérica.
- `URLError`, que urllib usa para los timeouts de conexión dentro de `h.request`, e `IncompleteRead` escapan sin capturar.
- El panel y el preflight solo cuentan SUBMISSION_UNKNOWN. El CLI de dry-run pasa `unresolved_submission_count=0` fijo, aunque exige un OMS vacío.

**903. Kill switch bloqueado.**
- El panel, que arranca automáticamente al iniciar sesión según `install-autostart.ps1`, retiene `qie-paper.lock` durante toda su vida.
- `kill-switch`, `recover` y `cancel-unfilled` necesitan ese mismo lock.
- El procedimiento de emergencia documentado (`operator-console.md:99-103`) falla en el modo normal de operación.

**905. Ruta live heredada.**
- `trader-broker/SKILL.md` documenta el MCP oficial de Alpaca, que según su README es "Set to `false` for live trading", y dice "The user does that themselves".
- `uvx alpaca-mcp-server` descarga la última versión en cada arranque.
- QIE prohíbe operar en real, pero esa prohibición no se aplica a esta ruta.

## 6. Supply chain y CI/CD

- **CI:** no hay `.github`, ni otro CI, ni pyproject. La suite está en rojo en el HEAD (2 fallos de test_repo).
- **Python:** solo stdlib más `websocket-client==1.8.0`, fijado pero sin hash.
- **Frontend:** caret ranges con `package-lock.json`. `dist/` está versionado: 460 KB de JS sin manifiesto ni build reproducible. No se pudo reconstruir porque npm está bloqueado.
- **Deriva src → dist (heurística):** 198 de 208 literales de `src/*.tsx` aparecen en el bundle. Los 10 que faltan son fragmentos JSX o CSS transformados por el compilador; no es concluyente.
- **Bundle:** `dangerouslySetInnerHTML` solo aparece en código interno de React, no en `src`. `localStorage` solo guarda el símbolo observado; el token de operador vive solo en memoria.
- **Cabeceras del panel:** CSP `script-src 'self'`, `frame-ancestors 'none'`, nosniff, no-store y no-referrer. Son correctas. El HTML de respaldo usa `'unsafe-inline'`.
- **Código peligroso:** no se encontró eval, exec dinámico (salvo `exec_module` para cargar módulos locales), pickle, yaml ni `shell=True`. `subprocess` solo en `trader-pelosi/ptr.py:342`, con lista de argumentos (pdftotext).
- **Secretos:** ninguno versionado (búsqueda de patrones PK/AK/AKIA/ghp/sk-/claves privadas). El ejemplo de MCP solo contiene marcadores.
- **URLs live:** fuera de los tests negativos, solo aparecen `LIVE_HOST` (constante sin uso) y la documentación del MCP.

## 7. Calidad de pruebas

**Cobertura aproximada por líneas** (`/tmp/qie-audit-E09/line_coverage.json`; las líneas ejecutables salen de `co_lines`, así que es una aproximación):

| Rango | Módulos |
|---|---|
| Sin pruebas o casi | `qie-research/code_provenance.py` 0 %; `qie-paper/operator_cli.py` 14,5 %; `qie-research/operator_cli.py` 12,8 % (puntos de entrada reales: dashboard, kill-switch, recover y cancel prácticamente sin probar) |
| Baja en seguridad | secret_store 58,6 % (rama DPAPI no ejecutable en Linux); paper_private 67,4 %; alpaca_stream 68,4 %; process_lock 70,5 %; dashboard 72,1 %; operator_access 73,3 % |
| Alta | oms 89 %, preflight 93,5 %, reservations 82,9 %, risk_ledger 90,1 % |

**Clasificación de las pruebas.** Se leyeron completas las de seguridad y OMS/riesgo: test_qie_paper_execution, test_qie_paper_config, test_qie_alpaca_client, test_qie_secret_store, test_qie_process_lock, test_qie_dashboard y test_qie_private_panel (por cabecera y asserts), además de audit-tests. El resto se revisó por muestreo de cabeceras y fixtures.

1. **Verifican mocks o supuestos internos.**
   - test_qie_paper_execution sustituye `reservation_validator` y `risk_validator` por `lambda: True`, de modo que la reserva y el risk ledger reales nunca participan en el envío.
   - Los tests de permisos construyen el permiso con la misma frase pública, con lo que validan la tautología de 901.
   - Los tests DPAPI usan `protect`/`unprotect` falsos: DPAPI real nunca se ejecuta en CI ni en Linux.
2. **Resultados sintéticos.** Preflight, snapshots y dashboard usan hashes `"1"*64…` y `NOW` fijo. La frescura se prueba contra el reloj inyectado (ver FI-09).
3. **Huecos de pruebas negativas:**
   - 9 de las 11 respuestas de FI-02;
   - Host ajeno;
   - kill switch con el lock retenido;
   - carrera del lock;
   - evento venenoso;
   - truncado de cola;
   - reutilización tras perder el OMS;
   - desfase en el kill switch.
4. **Contrato A02.** `audit-tests/test_a02_safety_contract.py` solo cubre módulos heredados (trader-risk, entry, broker y alerts); ningún contrato de seguridad cubre qie-paper.
5. **Baseline.** 589 tests verdes que no ejercitan esas rutas no constituyen una garantía. Todos los escenarios FI deberían portarse a `tests/` (911).

## 8. Respuestas al perfil

- **DPAPI.** El ámbito es el usuario (flag 0x1 = UI_FORBIDDEN). Protege frente a otros usuarios y frente a la copia del fichero a otra máquina (salvo perfiles itinerantes), no frente a malware del mismo usuario. En Linux falla cerrado y no escribe en claro (FI-13).
- **Separación paper/live.** Sólida en qie-paper (FI-01). Débil en la ruta heredada (905).
- **APIs del panel:**
  - bind a loopback impuesto;
  - Host sin validar (900);
  - CSRF irrelevante, porque solo hay GET y POST devuelve 501;
  - token con comparación en tiempo constante, sin rate limit, sin rotación ni caducidad;
  - CORS cerrado.
- **Nonces, caducidad y reutilización.** TTL ≤900 s y la caducidad se verifica. No hay nonce. La reutilización solo la frena el OMS (901).
- **Replay.** Los eventos de trade_updates duplicados se deduplican por `execution_id`, pero dejan RECONCILE repetidos (904).
- **Integridad de snapshots.** SHA-256 sin clave (907).
- **TOCTOU.**
  - Reserva y OMS están en ficheros SQLite distintos, sin transacción común; la carrera sobre el mismo intent la cubre el índice único.
  - Lock de proceso: carrera confirmada (908).
- **SQLite/WAL.** `synchronous=FULL` y `BEGIN IMMEDIATE` están bien. Los lectores son `mode=ro` + `query_only`. WAL exige el mismo host, así que no debe usarse una unidad de red (SQLite). La corrupción de bytes falla cerrado.
- **Recuperación tras reinicios.** Fail-closed pero frágil (902/FI-04). PREPARED es seguro, porque el POST ocurre después de SUBMIT_STARTED.
- **Logs.** No filtran secretos: el log de errores del panel guarda solo la ruta, el tipo y la línea, `Credentials.__repr__` está redactado, y `_safe` y el validador de auditoría bloquean claves con forma de secreto. Pero no hay auditoría real ni alertas (910). Los logs stdout/stderr no rotan.
- **Supervisión y disponibilidad.** La tarea programada reinicia 3 veces. No hay health check ni watchdog de los hilos observadores.
- **Backups.** Inexistentes para los ledgers de qie-paper (910).
- **Prompt injection.** Afecta a la ruta trader-* + MCP (905) y a la autoautorización (901).

## 9. Recomendaciones (KEEP / IMPROVE / …)

- **KEEP:**
  - allowlist de endpoint y rutas;
  - redirecciones desactivadas;
  - `live_trading_forbidden`;
  - preflight con 0 posiciones y 0 órdenes;
  - `BEGIN IMMEDIATE` en las reservas;
  - redacción de credenciales;
  - CSP;
  - lectores de solo lectura;
  - fail-closed de DPAPI fuera de Windows.
- **BLOCK** cualquier cableado de envío paper hasta cerrar 901, 902, 903 y 900.
- **IMPROVE:**
  - Host allowlist y autenticación global del panel (900);
  - HMAC y nonce en los permisos (901);
  - clasificador de errores del envío (902);
  - kill switch sin lock (903);
  - validar antes de persistir (904);
  - HMAC y ancla de los ledgers (907);
  - lock del sistema operativo (908);
  - BOUND hasta RELEASED (909).
- **ADD:**
  - eventos de auditoría y alertas;
  - backups verificados;
  - CI (pytest en Windows y Linux);
  - escenarios FI como tests;
  - build reproducible del frontend.
- **REMOVE o aislar:** trader-broker y la configuración del MCP de la distribución QIE (905), y el reaprovechamiento del túnel de KOGNIT.

## 10. Incertidumbres residuales

- No se inspeccionó la configuración real de cloudflared ni de Cloudflare Access, ni el equipo Windows. Tampoco DPAPI real.
- La cobertura es aproximada (trazado propio, no coverage.py).
- El análisis de la deriva src→dist es heurístico.
- No se verificó si Alpaca rechaza `client_order_id` duplicados.
- trade_updates, stream_service, alpaca_stream, chart_history y research_supervisor se revisaron solo de forma parcial.
