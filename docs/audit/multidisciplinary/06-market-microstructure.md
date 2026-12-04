# 06 — Microestructura y ejecución electrónica

**Experto:** E04, especialista en microestructura y ejecución electrónica · **IDs:** QIE-AUD-400 a 417 · **Baseline:** `main@0c8ad5b` (2026-12-03) · **Fecha:** 2026-12-03

## 1. Veredicto

La capa de ejecución de QIE tiene un **diseño defensivo bien orientado pero incompleto, y no se ha probado de extremo a extremo**. Puntos fuertes: allowlist de endpoint paper, gates independientes (modo, red, autorización), `client_order_id` determinista, nada de reenvíos tras un timeout, OMS append-only con cadena SHA-256, dedupe global de `execution_id` y verificación exacta de las patas del bracket. Pero:

1. **La ruta de envío no está cableada** (ningún comando llama a `paper_orchestrator.execute` / `submit_once`). El ciclo señal → cierre nunca se ha ejecutado contra Alpaca Paper, y el control anti-duplicado del preflight (`unresolved_submission_count`) no tiene ninguna fuente productiva (QIE-AUD-404).
2. Hay **cuatro defectos P1 confirmados** que, en cuanto se cablee el envío, permitirían **considerar cerrada o inexistente una posición que sigue abierta** (400), **perder fills y cierres** (401, 405) o **dejar una posición overnight sin protección** (402). Hay además un P1 probable: la verificación de la protección depende de un comando manual y de campos opcionales de la API (410).
3. **IEX + Alpaca Paper no son un banco de pruebas realista de ejecución.** Sirven como prueba de integración, no como evidencia de ejecutabilidad ni de expectativa neta (412).

**Nota de la dimensión "Ejecución y microestructura": 3,0/10** (cobertura ~95 %). No he encontrado ningún P0, porque hoy el sistema no puede enviar órdenes. Los P1 400/401/402/404/405/410 deben **bloquear la habilitación del envío paper** hasta que se corrijan.

## 2. Alcance y método

- **Lectura íntegra, línea a línea:** `qie-paper/{alpaca_client, alpaca_stream, oms, execution, bracket_reconciliation, broker_preflight, preflight, trade_updates, recovery}.py`, `trader-broker/ticket.py` y `SKILL.md`, `docs/contracts/paper-oms-v1.md`, `paper-recommendation-preflight-v1.md` y `docs/operations/alpaca-paper-runbook.md`.
- **Secundarios leídos por su papel en el ciclo:** `reservations.py`, `paper_orchestrator.py`, `stream_service.py`, `stream_runtime.py` (completos), y partes de `operator_cli.py`, `risk_ledger.py` y `snapshots.py`. `recommendation.py` no se revisó: solo interviene en el ciclo a través de `release_for_paper`.
- **Tests del ámbito:** `python3 -m pytest -q -p no:cacheprovider` sobre los 10 archivos asignados → **55 passed, 4 subtests, 2,3 s**.
- **Fault injection:** `scripts/E04_fault_injection.py`, 18 escenarios, solo con fakes, sin red ni credenciales, en 2,0 s. Resultados en `/tmp/qie-audit-E04/E04_fault_injection_results.json`. Comando: `python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py`.
- **Investigación externa:** documentación oficial de Alpaca (órdenes, WebSocket, paper, DELETE, POST, changelog de group fields, market data), el plan LULD y prensa sectorial sobre la cuota de IEX (ver §8). WebFetch estuvo temporalmente limitado por cuota; las fuentes que cito se consultaron después de la restauración.
- No se contactó con Alpaca, no se usaron credenciales y no se modificó nada fuera de `docs/audit/multidisciplinary/` y `/tmp/qie-audit-E04/`.

## 3. Reconstrucción operativa del ciclo de la orden

| Paso | Componente | Qué ocurre | Estado / persistencia | Observación del auditor |
|---|---|---|---|---|
| 1. Señal | qie-research → `paper_orchestrator.Proposal` | Entrada, stop y target fijados en `decision_at` a partir de barras IEX | — | Precios sin cuantizar a tick (409) |
| 2. Sizing + riesgo | `paper_orchestrator.prepare` | `size_long` con 0 decimales; `risk_decision_hash` | — | |
| 3. Reserva | `reservations.reserve` | ACTIVE; agregado ≤200 de riesgo y ≤16000 de nocional; caduca con la recomendación | SQLite | La reserva deja de contar al caducar (406) |
| 4. Preflight | `broker_preflight.collect` → `preflight.evaluate_preflight` | 5 GET (cuenta, activo, reloj, órdenes abiertas, posiciones) + salud de datos | Informe con hash | Sin checks de spread, quote, halt ni tick (413); `unresolved=0` y posiciones locales `()` literales en el dry-run (404) |
| 5. Permiso | `oms.create_owner_permit` | Respuesta exacta "AUTORIZO PAPER QIE <hash12>", TTL de 300 s | — | Latencia humana sin revalidar el precio (414) |
| 6. Intent | `oms.build_intent` | `client_order_id = qie-` + hash del núcleo | — | Idempotencia correcta |
| 7. Bind + registro | `validate_and_bind` → `register_intent` → `mark_submit_started` | BOUND → PREPARED → SUBMITTING | SQLite WAL, synchronous=FULL | Un reinicio en medio es seguro pero sin salida (407, F13) |
| 8. Envío | `alpaca_client.execute` POST /v2/orders | Bracket limit DAY, `extended_hours=false` | ACK / UNKNOWN / REJECTED | 5xx, URLError y 2xx corrupto mal clasificados (403). **No hay llamador productivo (404)** |
| 9. Fills | WebSocket `trade_updates` → `trade_updates.apply` | RECONCILE + FILL | SQLite | Cualquier evento no previsto tumba la conexión (401); cantidades sin fuente de verdad (405) |
| 10. Bracket | `execution.reconcile_bracket` (solo desde `recover` manual) | GET nested; verifica group, roles y precios | BRACKET_SYNC | Depende de `group_*` opcionales y de un comando manual (410) |
| 11. Salida | Patas TP/SL en el broker | LEG_FILL ⇒ CLOSED | SQLite | Sin liquidación en el risk ledger (405) |
| 12. Fin de día | — | **No existe** | — | Las patas DAY expiran y la posición pasa la noche sin stop (402) |
| 13. Cancelación | `cancel_unfilled_entry` (CLI) | DELETE ⇒ CANCELED inmediato | Terminal | Carrera con un fill ⇒ posición fantasma (400) |
| 14. Recuperación | `recovery.reconcile_all` (CLI) | GET by client_order_id + nested | | Sin aislamiento por intent; CANCELED y PREPARED excluidos (400, 407) |

### Respuesta a las comprobaciones explícitas del mandato

- **¿Puede duplicar órdenes?** Con el diseño actual es poco probable. El `client_order_id` es determinista, `register_intent` es único por intent y no hay reenvío automático; según la documentación, Alpaca trata el `client_order_id` como identificador único. Quedan dos riesgos residuales: (a) el control del preflight que impediría una segunda recomendación mientras la primera está en vuelo no tiene fuente productiva (404); (b) el legacy `trader-broker` no usa `client_order_id`, así que un reintento vía MCP puede duplicar (415).
- **¿Puede perder estado?** **Sí.** Ocurre en la carrera cancel/fill (400, F12), con eventos perdidos por desconexiones forzadas (401, F10), con un `partial_fill` perdido (405, F06) y con un RECONCILE `filled` sin cantidades (405, F06b).
- **¿Puede exceder el riesgo reservado?** A nivel de ledger de reservas, **sí** (406, F16). Hoy lo impide la regla del preflight de cero órdenes y cero posiciones en el broker. Además, el riesgo efectivo puede superar 1 EUR por gaps a través del stop y por el overnight (402).
- **¿Puede mantener posiciones sin protección?** **Sí.** Al cierre (patas DAY expiradas, 402), con una pata rechazada sin reacción automática (411, F14) y mientras no se ejecute `recover` para verificar el bracket (410).
- **¿Puede considerar cerrada una posición abierta?** **Sí,** en la carrera cancel/fill (400). Y a la inversa: puede creer abierta una posición ya cerrada si los eventos de la pata se pierden (401/410).

## 4. Resultados de fault injection (resumen)

| ID | Fallo inyectado | Resultado observado | Juicio |
|---|---|---|---|
| F01 | `socket.timeout` tras POST | SUBMISSION_UNKNOWN, 1 POST | Correcto |
| F01b | GET by client_order_id ⇒ 404 | AlpacaClientError; sigue UNKNOWN | Sin transición NOT_FOUND (407) |
| F02 | `URLError(timeout)` en POST | Excepción no tipada; SUBMITTING | Defecto (403) |
| F03 | HTTP 500/502/503/504 tras POST | AlpacaClientError; SUBMITTING | Defecto (403) |
| F04 | 429/408/422/403 | Todos REJECTED | 429/408 mal clasificados (403) |
| F05 | 200 con JSON truncado | AlpacaClientError; SUBMITTING | Defecto (403) |
| F06 | `partial_fill` perdido + fill final | PARTIALLY_FILLED (1) con broker `filled` (2) | Defecto (405) |
| F06b | RECONCILE `filled` sin FILL | FILLED, cantidad 0, precio None | Defecto (405) |
| F07 | Fill duplicado | OmsError; RECONCILE ya escrito (5→6 eventos) | No idempotente (401, 416) |
| F08 | `new` después de `fill` | OmsError de regresión | Debería ignorarse (401) |
| F09 | 8 eventos y 5 estados oficiales | Todos rechazados | Defecto (401, 408) |
| F10 | Orden ajena antes de un fill QIE en el WebSocket | 5 TradeUpdateError ⇒ StreamRuntimeError; 0 fills aplicados; OMS ACKNOWLEDGED | Defecto (401)* |
| F11 | Pata antes de BRACKET_SYNC / sin `group_id` | OmsError / TradeUpdateError | Defecto (401, 410) |
| F12 | DELETE 204 + fill concurrente | OMS CANCELED; fill y GET rechazados; recovery 0 intents | **Defecto grave (400)** |
| F13 | Reinicio tras PREPARED | Reintento bloqueado; recovery lo ignora | Seguro pero huérfano (407) |
| F13b | Reinicio tras SUBMIT_STARTED + otro intent | Un 404 aborta toda la recuperación | Defecto (407) |
| F14 | `stop_loss` rechazada con la entrada llena | PROTECTION_ERROR, sin acción; filled=0 | Defecto (411, 405) |
| F14b | Nested sin `group_*` | Falla cerrado (UNVERIFIED) tras escribir RECONCILE | Dependencia frágil (410) |
| F15 | Patas DAY expiradas con la posición abierta | PROTECTION_ERROR; nada cancela ni cierra | Defecto (402) |
| F16 | Reserva BOUND caducada | Tercera reserva aceptada (300 > 200) | Defecto (406) |
| F17 | Precios sub-penny | Payload con 40.123 / 39.2051 | Defecto (409) |
| F18 | Entrada cancelada + patas canceladas | PROTECTION_ERROR sin posición | Falso positivo (411) |

\* En F10 el socket falso reenvía el mismo evento en cada reconexión para mostrar el agotamiento del presupuesto. En la realidad Alpaca no reenvía eventos, y el efecto típico sería perder los eventos emitidos durante la ventana de reconexión (2-60 s de backoff). Ambos efectos se derivan directamente del código (`stream_runtime.py:97-131`).

## 5. IEX, SIP, históricos, tiempo real, Paper y precios ejecutables

| Fuente de precio | Qué representa | Uso en QIE | Sesgo respecto al precio ejecutable |
|---|---|---|---|
| IEX en tiempo real (barras de 1 min) | Solo operaciones ejecutadas en IEX (cuota ~2,75 % en jul. 2025 y >5 % a finales de oct. 2026, según prensa sectorial) | Señal, salud del stream, decisión | OHLC más estrecho que el consolidado; minutos sin barra en valores poco negociados en IEX; máximos y mínimos de la señal no son alcanzables tal cual |
| IEX histórico (REST) | Igual, con reparación de huecos | Investigación y backtests | Los backtests sobre IEX estiman mal rangos, volumen y tasa de toque de los límites |
| SIP consolidado | 100 % del volumen (CTA/UTP) | No usado (coste) | Referencia correcta de NBBO y de prints |
| Alpaca Paper | Fill simulado cuando la orden es marketable contra el NBBO; sin comprobar tamaño; parciales aleatorios el 10 % de las veces; sin impacto, cola, slippage por latencia ni mejora de precio | Toda la "ejecución" de QIE | Para 1 acción en valores líquidos el precio es razonablemente realista. Para límites pasivos no hay cola ni selección adversa; los stops en gaps y halts sí se ven, pero sin la latencia real |
| Precio potencialmente ejecutable | NBBO en el instante de llegada, más spread, cola y halt | No medido | No hay registro de quote al envío ni al fill (412, 413) |

**¿Producen IEX + Paper una falsa sensación de realismo?** **Parcialmente sí.** Para 1 acción el impacto es nulo y el spread del NBBO sí se cobra, de modo que Paper no es descabellado como precio. La falsa sensación viene de tres fuentes:

- La señal se calcula sobre IEX, pero se rellena contra el NBBO (dos universos de precio distintos).
- Los límites pasivos se llenan sin cola. El replay de investigación llena además en la apertura de la barra.
- La latencia humana (permiso de 300-900 s) y la orden DAY que sigue viva tras caducar la señal introducen una selección adversa que ni el backtest ni Paper miden.

Con riesgo de 1 EUR (~1,1 USD) por acción y un tope nocional de 50 EUR (precio ≤ ~58 USD), un spread de 0,02-0,05 USD por lado ya supone **2-5 % de R por lado**. Un gap a través del stop, o una pausa LULD de 5 minutos con bandas del 5-10 % (dobladas en los últimos 25 minutos para Tier 1), puede convertir 1R en varios R. Paper debe tratarse como **prueba de integración**, no como validación de la expectativa neta.

**Otros aspectos microestructurales:**

- **Tick size:** no se cuantiza (409); Alpaca rechaza el sub-penny.
- **Halts:** no se comprueban (413).
- **Cola y market impact:** no se modelan (412).
- **Latencia:** no se mide ni hay timestamps de quote.
- **Gaps:** solo los cubre el stop de la pata, que es una orden stop (market al dispararse), con riesgo de slippage en el gap.

## 6. Hallazgos

| ID | Sev. | Estado | Título |
|---|---|---|---|
| QIE-AUD-400 | P1 | confirmado | Un DELETE aceptado (HTTP 204) se registra como cancelación firme: la carrera cancel/fill deja una posición abierta que el OMS cree CANCELED y que recovery ignora |
| QIE-AUD-401 | P1 | confirmado | Cualquier trade_update no mapeable lanza excepción dentro del bucle WebSocket: tumba la conexión, pierde los eventos del intervalo de reconexión y con 5 fallos detiene el servicio |
| QIE-AUD-402 | P1 | confirmado | Sin cancelación al expirar la recomendación ni cierre de fin de día: la entrada limit DAY vive hasta el cierre y las patas DAY expiran dejando posición overnight sin protección |
| QIE-AUD-403 | P2 | confirmado | Fallos ambiguos tras POST mal clasificados: 5xx, 2xx con cuerpo no JSON y URLError no pasan a SUBMISSION_UNKNOWN |
| QIE-AUD-404 | P1 | confirmado | La ruta de envío real no está cableada y el control anti-duplicado del preflight no tiene fuente productiva (unresolved_submission_count, posiciones locales y stream_connected fijados en el dry-run) |
| QIE-AUD-405 | P1 | confirmado | El OMS no tiene una fuente de verdad de cantidades: no importa filled_qty/filled_avg_price del REST, proyecta estados contradictorios y los fills de salida nunca se liquidan en el ledger de riesgo |
| QIE-AUD-406 | P2 | confirmado | Las reservas BOUND dejan de contar en el límite agregado al expirar la recomendación y no se liberan por fills/cierres |
| QIE-AUD-407 | P2 | confirmado | Recovery sin aislamiento por intent y sin resolución de 'orden no encontrada'; intents PREPARED huérfanos sin salida |
| QIE-AUD-408 | P2 | confirmado | Mapeo de estados de orden incompleto respecto a Alpaca (pending_cancel, done_for_day, replaced, pending_replace, held...) |
| QIE-AUD-409 | P2 | confirmado | Sin normalización ni validación de tick size ni de la regla de 0,01 USD del stop frente al precio base |
| QIE-AUD-410 | P1 | probable | La verificación de la protección bracket depende de un comando manual ('recover') y de campos opcionales group_id/group_role no documentados para el WebSocket trade_updates ni para paper |
| QIE-AUD-411 | P2 | confirmado | PROTECTION_ERROR se detecta pero no desencadena ninguna acción, y produce falsos positivos con entradas canceladas |
| QIE-AUD-412 | P2 | probable | IEX + Alpaca Paper dan una sensación de realismo parcial: señales sobre un ~3-5 % del volumen, fills simulados contra NBBO sin cola, impacto, latencia ni mejora de precio |
| QIE-AUD-413 | P2 | confirmado | El preflight no evalúa calidad de ejecución: ni spread/quote, ni distancia del límite al precio actual, ni halts/LULD, ni tick; y exige fractionable sin necesidad |
| QIE-AUD-414 | P2 | confirmado | La latencia humana de aprobación (permiso hasta 300-900 s) y el límite fijo de decisión no se reconcilian con el mercado |
| QIE-AUD-415 | P2 | confirmado | Legacy trader-broker: etiqueta 'PAPER' por defecto independiente de la cuenta real, sin client_order_id ni reconciliación de 'failed', flatten con ventana sin protección |
| QIE-AUD-416 | P3 | confirmado | Aplicación de trade_updates no atómica y coste O(n^2) por verificación de cadena en cada append |
| QIE-AUD-417 | P3 | probable | Stream de mercado: solo canal 'bars' IEX, sin 'updatedBars' ni barras en minutos sin operaciones IEX, lo que genera huecos y reparaciones constantes en símbolos poco negociados en IEX |

### QIE-AUD-400 — Un DELETE aceptado (HTTP 204) se registra como cancelación firme: la carrera cancel/fill deja una posición abierta que el OMS cree CANCELED y que recovery ignora

- **Experto:** E04
- **Categoría:** Cancelaciones / race conditions
- **Severidad:** P1
- **Estado:** confirmado
- **Confianza:** alta: reproducido con fakes (F12) y lectura inequívoca; la doc oficial dice que 204 solo significa 'accepted'
- **Ubicación:** qie-paper/execution.py:142-157; qie-paper/oms.py:594-596; qie-paper/recovery.py:20-23
- **Fragmento:**

```python
if response.status_code not in {200, 202, 204}:
    raise ExecutionError(...)
oms_module.reconcile(connection, intent_id, state.broker_order_id, "canceled", now)
...
IntentStatus.CANCELED: {IntentStatus.CANCELED},
...
terminal = {"PREPARED", "CANCELED", "REJECTED"}
```

- **Esperado:** Tras DELETE la orden debe quedar en PENDING_CANCEL local hasta confirmar por trade_updates 'canceled' o GET; un fill concurrente debe prevalecer sobre la intención de cancelar.
- **Real:** El OMS escribe RECONCILE 'canceled' inmediatamente; CANCELED es terminal: el fill posterior (stream o REST) se rechaza como 'regresión' y recovery salta los CANCELED. Resultado F12: broker con posición y patas vivas, OMS CANCELED filled=0.
- **Causa raíz:** Se confunde aceptación de la petición de cancelación con su efecto; matriz de transiciones sin estado intermedio ni prioridad del fill.
- **Impacto técnico:** Pérdida de estado; posición 'fantasma' fuera de control del OMS; los eventos de las patas posteriores tampoco se aplican.
- **Impacto financiero:** Posición de hasta 50 EUR nocional sin contabilizar; riesgo no limitado si las patas expiran al cierre (ver QIE-AUD-402).
- **Impacto operativo:** El panel muestra 'cancelada' mientras existe exposición; el preflight siguiente lo detectaría solo vía posiciones del broker (positions_match) y bloquearía sin explicación.
- **Evidencia interna:** F12 en scripts/E04_fault_injection.py; operator_cli.py:354-366 expone cancel-unfilled en producción.
- **Evidencia externa:** https://docs.alpaca.markets/reference/deleteorderbyorderid ('otherwise accepted with return status 204'); https://docs.alpaca.markets/docs/orders-at-alpaca (pending_cancel; cancel posible hasta filled/canceled/expired)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # escenario F12
- **Solución:** Añadir CANCEL_REQUESTED/PENDING_CANCEL; tras 204 hacer polling GET /v2/orders/{id}?nested=true hasta estado terminal; permitir FILLED/PARTIALLY_FILLED desde CANCEL_REQUESTED y desde CANCELED si llega execution_id nuevo (con alerta); recovery debe revisar CANCELED recientes del día.
- **Alternativas:** Cancelar vía replace o confiar solo en el stream (insuficiente si el stream cae).
- **Riesgo de la solución:** Bajo: cambia la matriz de estados; requiere tests de transición.
- **Esfuerzo:** M
- **Dependencias:** QIE-AUD-401 (stream fiable)
- **Criterios de aceptación:** Un fill posterior a un DELETE 204 termina en FILLED con la posición y patas registradas; recovery reconcilia CANCELED de la sesión.
- **Test de regresión:** Test: ACK -> cancel 204 -> trade_update fill -> estado FILLED; y GET nested 'filled' tras cancel -> FILLED.

### QIE-AUD-401 — Cualquier trade_update no mapeable lanza excepción dentro del bucle WebSocket: tumba la conexión, pierde los eventos del intervalo de reconexión y con 5 fallos detiene el servicio

- **Experto:** E04
- **Categoría:** Alpaca WebSocket / reconciliación
- **Severidad:** P1
- **Estado:** confirmado
- **Confianza:** alta: F07-F11 reproducidos con socket falso; la lista oficial de eventos incluye 8 que el parser rechaza
- **Ubicación:** qie-paper/trade_updates.py:65-82,116-127; qie-paper/stream_service.py:80-90; qie-paper/stream_runtime.py:97-106,118-131
- **Fragmento:**

```python
allowed = {"new", "accepted", "pending_new", "partial_fill", "fill",
           "canceled", "expired", "rejected"}
...
    raise TradeUpdateError("trade update identity is invalid")
...
            on_update(frame)
...
            if maximum_failures is not None and failures >= maximum_failures:
                raise StreamRuntimeError("stream retry budget exhausted")
```

- **Esperado:** Eventos desconocidos, de órdenes ajenas, duplicados o tardíos se registran y se ignoran (cuarentena) sin cerrar la conexión; tras cada reconexión se hace un REST reconcile completo porque Alpaca no documenta replay.
- **Real:** done_for_day, pending_cancel, replaced, order_cancel_rejected, pending_replace, stopped, suspended, calculated -> TradeUpdateError; orden manual (client_order_id sin 'qie-') -> TradeUpdateError; fill duplicado -> OmsError; 'new' tras 'fill' -> OmsError; pata antes de BRACKET_SYNC -> OmsError. En F10 la conexión cae antes del fill QIE, el contador de fallos nunca se resetea (solo vuelve a 0 si connect_once retorna normalmente) y a los 5 fallos el servicio termina; OMS queda ACKNOWLEDGED.
- **Causa raíz:** Diseño 'fail-closed' aplicado al transporte en lugar de al estado; ausencia de reconciliación REST tras reconexión.
- **Impacto técnico:** Pérdida de fills y de cierres por stop/target; estado OMS desfasado del broker.
- **Impacto financiero:** Posición abierta no reconocida o cierre no registrado; P&L y límites de pérdida incorrectos.
- **Impacto operativo:** El stream de trading se detiene sin que nadie lo vea hasta revisar stream-health; requiere 'recover' manual.
- **Evidencia interna:** F07, F08, F09, F10, F11. Fallos no se resetean: stream_runtime.py:120-123.
- **Evidencia externa:** https://docs.alpaca.markets/docs/websocket-streaming (lista de eventos comunes y menos comunes; la página no menciona replay de eventos perdidos)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F07-F11
- **Solución:** Separar parse/apply: eventos no reconocidos o ajenos -> log + ignorar; duplicados -> no-op idempotente; regresiones -> ignorar con métrica; tras cada (re)conexión ejecutar reconcile REST de intents activos; resetear contador de fallos tras N minutos sanos; soportar todos los eventos documentados.
- **Alternativas:** Sustituir stream por polling REST cada 2-5 s (1 orden activa, suficiente); usar SSE si estuviera disponible.
- **Riesgo de la solución:** Medio: ignorar eventos exige métricas para no ocultar defectos.
- **Esfuerzo:** M
- **Dependencias:** QIE-AUD-405, QIE-AUD-410
- **Criterios de aceptación:** Inyectar evento ajeno + duplicado + done_for_day entre eventos válidos no cierra la conexión y los fills válidos se aplican.
- **Test de regresión:** Test de stream_runtime con FakeSocket como F10 esperando fills procesados=1 y 0 fallos.

### QIE-AUD-402 — Sin cancelación al expirar la recomendación ni cierre de fin de día: la entrada limit DAY vive hasta el cierre y las patas DAY expiran dejando posición overnight sin protección

- **Experto:** E04
- **Categoría:** Bracket / time_in_force / riesgo de ejecución
- **Severidad:** P1
- **Estado:** confirmado
- **Confianza:** alta: no existe código de flatten ni cancelación automática (grep); semántica DAY confirmada en docs Alpaca; F15
- **Ubicación:** qie-paper/oms.py:230-244; qie-paper/preflight.py:187; qie-paper/execution.py:142-157 (única cancelación, manual vía operator_cli.py:354-366)
- **Fragmento:**

```python
"type": "limit",
"limit_price": intent.limit_price,
"time_in_force": "day",
"extended_hours": False,
"order_class": "bracket",
```

- **Esperado:** La orden de entrada se cancela al llegar intent.expires_at (minutos) y toda posición se cierra (cancelar patas + venta) antes de un corte (p. ej. 15:50 ET), coherente con 'sin overnight'.
- **Real:** La recomendación expira en minutos pero la orden DAY puede llenarse horas después (selección adversa); si ni target ni stop se ejecutan, las patas DAY expiran al cierre y la posición pasa la noche sin stop. OMS solo marca PROTECTION_ERROR.
- **Causa raíz:** El ciclo de vida de la orden no está ligado al de la señal; no existe componente de gestión de posición intradía.
- **Impacto técnico:** Exposición fuera de horario; gap de apertura sin stop.
- **Impacto financiero:** Pérdida no acotada por el stop de 1 EUR (gap overnight puede superar varios R).
- **Impacto operativo:** Violación de la restricción aprobada 'sin overnight'; depende de que el operador lo recuerde.
- **Evidencia interna:** F15; grep sin resultados de flatten/close_position en qie-paper y qie-research; legacy trader-broker/SKILL.md:122-125 reconoce que las patas DAY terminan al cierre.
- **Evidencia externa:** https://docs.alpaca.markets/docs/orders-at-alpaca (day: 'If unfilled after the closing auction, it is automatically canceled'; bracket TIF day o gtc)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F15; grep -rn -i 'flatten\|close_position' qie-paper qie-research
- **Solución:** Supervisor de órdenes: cancelar entrada no llenada en expires_at (con confirmación por GET), y a T-10 min del cierre cancelar patas y enviar venta limit/market de cierre con su propio client_order_id determinista; bloquear nuevas entradas si quedan < X min.
- **Alternativas:** Usar 'cls' no es compatible con bracket; usar GTC alargaría aún más la exposición (rechazado).
- **Riesgo de la solución:** Medio: introduce una nueva orden mutante; requiere la misma disciplina idempotente.
- **Esfuerzo:** M
- **Dependencias:** QIE-AUD-400, QIE-AUD-401
- **Criterios de aceptación:** Ninguna posición QIE abierta a 16:00 ET en simulación; entradas no llenadas canceladas <= 5 s tras expires_at.
- **Test de regresión:** Test con reloj inyectado: intent expirado -> cancel; 15:50 ET con posición -> flatten idempotente.

### QIE-AUD-403 — Fallos ambiguos tras POST mal clasificados: 5xx, 2xx con cuerpo no JSON y URLError no pasan a SUBMISSION_UNKNOWN

- **Experto:** E04
- **Categoría:** Timeouts ambiguos / reintentos
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: F02, F03, F05 reproducidos; urllib.error.URLError no es subclase de ConnectionError
- **Ubicación:** qie-paper/alpaca_client.py:182-198; qie-paper/execution.py:78-96
- **Fragmento:**

```python
except (TimeoutError, socket.timeout, ConnectionError) as exc:
    if request.operation == "SUBMIT_ORDER":
        raise AmbiguousSubmitError(...)
...
if request.operation == "SUBMIT_ORDER" and 400 <= response.status_code < 500:
    raise DefinitiveRejectError(...)
raise AlpacaClientError("Alpaca paper request failed with HTTP %d" ...)
```

- **Esperado:** Todo resultado de POST que no sea 2xx parseable o 4xx definitivo (5xx, 408, cuerpo corrupto, URLError/SSL/IncompleteRead) debe registrarse como SUBMISSION_UNKNOWN; 429 como 'no aceptada, reintentable'.
- **Real:** 500/502/503/504 y JSON truncado con 200 -> excepción y OMS en SUBMITTING; URLError -> excepción no envuelta; 429 y 408 -> REJECTED definitivo.
- **Causa raíz:** Clasificación por tipo de excepción y rango HTTP incompleta.
- **Impacto técnico:** Estado intermedio inconsistente; el llamador recibe excepción en vez de estado.
- **Impacto financiero:** Bajo directo (recovery trata SUBMITTING como pendiente y Alpaca rechaza client_order_id duplicado), pero un operador podría reintentar con otra recomendación mientras la primera existe.
- **Impacto operativo:** Confusión operativa; motivos de rechazo engañosos (429 como rechazo de negocio).
- **Evidencia interna:** F02, F03, F04, F05.
- **Evidencia externa:** https://docs.alpaca.markets/reference/postorder (403/422 documentados; 429 no documentado en la página)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F02-F05
- **Solución:** Envolver todo el bloque sender+parse en try y mapear: 2xx no parseable/5xx/408/URLError/OSError/HTTPException -> AmbiguousSubmitError; 429 -> RateLimited (estado NOT_SENT reintentable con el mismo client_order_id).
- **Alternativas:** Reintentar automáticamente el POST con el mismo client_order_id (Alpaca rechaza duplicados): aceptable solo tras GET by client_order_id negativo.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** ninguna
- **Criterios de aceptación:** Cada clase de fallo de transporte produce SUBMISSION_UNKNOWN y nunca excepción no tipada.
- **Test de regresión:** Parametrizar test_qie_alpaca_client con 500/502/503/504/408/URLError/cuerpo truncado.

### QIE-AUD-404 — La ruta de envío real no está cableada y el control anti-duplicado del preflight no tiene fuente productiva (unresolved_submission_count, posiciones locales y stream_connected fijados en el dry-run)

- **Experto:** E04
- **Categoría:** Ciclo de vida / evidencia de ejecución
- **Severidad:** P1
- **Estado:** confirmado
- **Confianza:** alta: grep sin llamadores de paper_orchestrator.execute/submit_once fuera de tests; valores literales en operator_cli
- **Ubicación:** qie-paper/paper_orchestrator.py:176-185; qie-paper/operator_cli.py:168-176; qie-paper/broker_preflight.py:23-33
- **Fragmento:**

```python
result = modules["paper_orchestrator"].dry_run(
    prepared, credentials, modules["config"].research_network_config(True),
    modules["preflight"].DataHealth(
        "IEX", True, len(stream.open_gaps), stream.market_status, 90, calendar_hash,
    ), (), 0, ledger.kill_switch,
```

- **Esperado:** Antes de declarar preparación para paper debe existir una ruta de envío cableada, con unresolved_submission_count calculado del OMS (SUBMITTING/SUBMISSION_UNKNOWN), posiciones locales derivadas del OMS y estado real del stream de trading, y al menos un ciclo E2E observado en paper.
- **Real:** No existe comando que envíe órdenes; no hay función que calcule unresolved_submission_count ni local_positions desde el OMS; el dry-run usa (), 0 y stream_connected=True literales; el ciclo señal->cierre nunca se ha ejecutado contra Alpaca Paper.
- **Causa raíz:** Desarrollo por capas sin la capa de composición final.
- **Impacto técnico:** Las garantías anti-duplicado del preflight dependen de un argumento que hoy es un literal; si la ruta futura copia el dry-run, el control queda anulado.
- **Impacto financiero:** Ninguno inmediato (no se puede enviar); riesgo futuro de duplicados.
- **Impacto operativo:** Las afirmaciones de 'preparado para la primera orden paper' no tienen evidencia de ejecución.
- **Evidencia interna:** grep -rn 'submit_once\|paper_orchestrator\].execute' qie-paper -> solo definiciones; operator_cli.py:263-264 solo expone cancel-unfilled y recover como mutaciones.
- **Evidencia externa:** n/a
- **Reproducción:** grep -rn --include=*.py 'submit_once' qie-paper
- **Solución:** Implementar oms.unresolved_count(connection) y oms.local_positions(connection) y usarlos en dry-run y envío; DataHealth del stream de trading real; cablear un comando 'paper-submit' con process lock y E2E test con fake broker que recorra todo el ciclo.
- **Alternativas:** Mantener el envío deshabilitado hasta cerrar QIE-AUD-400/401/402.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** M
- **Dependencias:** QIE-AUD-400..402
- **Criterios de aceptación:** Un intent SUBMISSION_UNKNOWN en el OMS hace que el preflight devuelva SUBMISSION_UNKNOWN_EXISTS sin intervención manual.
- **Test de regresión:** Test E2E con fake broker: prepare->dry_run->submit->fills->bracket->cierre->settlement.

### QIE-AUD-405 — El OMS no tiene una fuente de verdad de cantidades: no importa filled_qty/filled_avg_price del REST, proyecta estados contradictorios y los fills de salida nunca se liquidan en el ledger de riesgo

- **Experto:** E04
- **Categoría:** Partial fills / reconciliación / P&L
- **Severidad:** P1
- **Estado:** confirmado
- **Confianza:** alta: F06, F06b, F14 reproducidos; record_settlement sin llamadores productivos
- **Ubicación:** qie-paper/oms.py:401-404,410-424,474; qie-paper/execution.py:133-137; qie-paper/risk_ledger.py:118-129
- **Fragmento:**

```python
elif event_type in {"ACK", "RECONCILE"}:
    broker_order_id = payload["broker_order_id"]
    broker_status = payload["broker_status"]
    status = _broker_status(broker_status)
...
    status = (IntentStatus.FILLED if filled == ... else IntentStatus.PARTIALLY_FILLED)
```

- **Esperado:** La cantidad llena y el precio medio deben reconciliarse contra filled_qty/filled_avg_price del broker (y position_qty de los eventos); el cierre por pata debe generar una liquidación en el risk ledger.
- **Real:** RECONCILE 'filled' sin FILL -> FILLED con filled_quantity=0 y average None; un partial_fill perdido deja PARTIALLY_FILLED con broker 'filled'; el estado depende del orden de eventos; nadie llama record_settlement, por lo que las pérdidas diaria/semanal nunca se alimentan desde la ejecución.
- **Causa raíz:** El modelo de eventos guarda solo el status del REST y no sus cantidades; falta el puente OMS->ledger.
- **Impacto técnico:** Posición, P&L y riesgo abierto mal calculados.
- **Impacto financiero:** Los stops de pérdida diaria (3 EUR) y semanal (6 EUR) no se activan por operaciones reales de paper.
- **Impacto operativo:** Panel con cifras incoherentes; conciliación manual.
- **Evidencia interna:** F06, F06b, F14 (filled=0 con entry filled).
- **Evidencia externa:** https://docs.alpaca.markets/docs/websocket-streaming (qty/price por evento, position_qty)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F06, F06b, F14
- **Solución:** Incluir filled_qty/filled_avg_price en RECONCILE y validar coherencia con la suma de FILL; derivar posición de position_qty/positions REST; al CLOSED calcular P&L realizado (entrada vs pata, en EUR con FX verificado) y llamar record_settlement idempotente por intent.
- **Alternativas:** Proyectar P&L directamente de /v2/account/activities (FILL).
- **Riesgo de la solución:** Medio.
- **Esfuerzo:** M
- **Dependencias:** QIE-AUD-401
- **Criterios de aceptación:** Tras cualquier secuencia de eventos/REST, filled_quantity == broker filled_qty y una salida genera exactamente una liquidación.
- **Test de regresión:** Property test de permutaciones de eventos (orden, duplicados, pérdidas) contra snapshot final.

### QIE-AUD-406 — Las reservas BOUND dejan de contar en el límite agregado al expirar la recomendación y no se liberan por fills/cierres

- **Experto:** E04
- **Categoría:** Riesgo reservado
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: F16; mitigado hoy porque el preflight exige 0 órdenes y 0 posiciones en el broker
- **Ubicación:** qie-paper/reservations.py:96-103,188-213; qie-paper/paper_orchestrator.py:129-133
- **Fragmento:**

```python
WHERE status IN ('ACTIVE', 'BOUND') AND expires_at >= ?
```

- **Esperado:** Una reserva ligada a una orden u posición viva debe contar hasta su cierre confirmado y liberarse solo entonces.
- **Real:** expires_at = expiración de la recomendación (minutos); después la reserva BOUND deja de sumar aunque la orden DAY o la posición sigan vivas; release() no tiene llamadores.
- **Causa raíz:** Vida de la reserva atada a la señal y no a la exposición.
- **Impacto técnico:** El control agregado de 2 EUR no es una invariante del sistema sino del preflight.
- **Impacto financiero:** Riesgo agregado excedible si se relaja la regla de una sola posición (máx. 4 previstas).
- **Impacto operativo:** Reservas zombis/expiradas sin conciliación.
- **Evidencia interna:** F16.
- **Evidencia externa:** n/a
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F16
- **Solución:** Estado de reserva ligado al OMS: BOUND hasta CLOSED/CANCELED confirmado; liberar en el mismo flujo que la liquidación.
- **Alternativas:** Calcular el riesgo agregado siempre desde OMS+broker en lugar de la tabla de reservas.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** QIE-AUD-405
- **Criterios de aceptación:** Una reserva BOUND con intent no terminal cuenta en el agregado aunque haya pasado expires_at.
- **Test de regresión:** Test de reservations con reloj avanzado y intent abierto.

### QIE-AUD-407 — Recovery sin aislamiento por intent y sin resolución de 'orden no encontrada'; intents PREPARED huérfanos sin salida

- **Experto:** E04
- **Categoría:** Recuperación / órdenes huérfanas
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: F01b, F13, F13b
- **Ubicación:** qie-paper/recovery.py:18-40; qie-paper/execution.py:103-117
- **Fragmento:**

```python
for initial in modules["oms"].list_states(connection):
    if initial.status.value in terminal:
        continue
    ...
        state = modules["execution"].reconcile_unknown(...)
```

- **Esperado:** Cada intent se reconcilia de forma independiente; un 404 persistente tras un plazo seguro (p. ej. > 60 s y doble consulta) lleva a NOT_SUBMITTED; PREPARED antiguos se cierran como ABANDONED liberando la reserva.
- **Real:** Un 404 (o cualquier error) en un intent aborta toda la recuperación; SUBMISSION_UNKNOWN con 404 no tiene transición; PREPARED es 'terminal' y queda huérfano con reserva BOUND.
- **Causa raíz:** Bucle sin manejo de errores por elemento y matriz de estados sin NOT_FOUND/ABANDONED.
- **Impacto técnico:** Recuperación frágil; bloqueos permanentes de nuevas órdenes.
- **Impacto financiero:** Indirecto.
- **Impacto operativo:** Requiere intervención manual en SQLite, contraria a la cadena de hash append-only.
- **Evidencia interna:** F01b, F13, F13b.
- **Evidencia externa:** n/a
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F01b, F13, F13b
- **Solución:** try/except por intent con informe; estados NOT_FOUND (tras ventana) y ABANDONED; listar órdenes del día con prefijo 'qie-' para detectar huérfanas del broker sin intent local.
- **Alternativas:** Reconciliar por GET /v2/orders?status=all&after=<inicio sesión> y casar por client_order_id.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** ninguna
- **Criterios de aceptación:** Un intent con 404 no impide reconciliar los demás; existe un camino documentado para cerrar SUBMISSION_UNKNOWN sin editar la base.
- **Test de regresión:** Test de recovery con dos intents, uno con 404.

### QIE-AUD-408 — Mapeo de estados de orden incompleto respecto a Alpaca (pending_cancel, done_for_day, replaced, pending_replace, held...)

- **Experto:** E04
- **Categoría:** Estados de órdenes
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: F09; lista oficial de estados en docs Alpaca
- **Ubicación:** qie-paper/oms.py:520-533
- **Fragmento:**

```python
mapping = {"new": ..., "accepted": ..., "pending_new": ..., "partially_filled": ...,
           "filled": ..., "canceled": ..., "expired": ..., "rejected": ...}
if value not in mapping:
    raise OmsError("unsupported broker order status")
```

- **Esperado:** Todos los estados documentados tienen proyección (p. ej. pending_cancel->CANCEL_REQUESTED, done_for_day->ACKNOWLEDGED/terminal del día, replaced->seguimiento de replaced_by).
- **Real:** Un GET con status pending_cancel/done_for_day/replaced hace fallar reconcile_unknown y reconcile_bracket (y por tanto recovery).
- **Causa raíz:** Subconjunto de estados elegido para el caso feliz.
- **Impacto técnico:** Reconciliación imposible en estados transitorios reales.
- **Impacto financiero:** Indirecto.
- **Impacto operativo:** Recovery falla durante la ventana de cancelación.
- **Evidencia interna:** F09.
- **Evidencia externa:** https://docs.alpaca.markets/docs/orders-at-alpaca (estados comunes y menos comunes)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F09
- **Solución:** Completar el mapeo y añadir estado CANCEL_REQUESTED; tratar 'held' (patas inactivas) explícitamente.
- **Alternativas:** n/a
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** QIE-AUD-400
- **Criterios de aceptación:** Cada estado documentado proyecta sin excepción.
- **Test de regresión:** Test parametrizado con la lista oficial.

### QIE-AUD-409 — Sin normalización ni validación de tick size ni de la regla de 0,01 USD del stop frente al precio base

- **Experto:** E04
- **Categoría:** Tick size / validación de precios
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: F17; reglas documentadas por Alpaca
- **Ubicación:** qie-paper/oms.py:195-202,247-273
- **Fragmento:**

```python
entry = _decimal(release.entry_price, "entry")
stop = _decimal(release.stop_price, "stop")
...
if not stop < entry < target:
```

- **Esperado:** Precios >= 1 USD con máx. 2 decimales (4 si < 1 USD), stop <= entry - 0,01 y redondeo conservador (entrada hacia abajo, stop hacia abajo, target hacia abajo) antes de calcular el riesgo.
- **Real:** Acepta 40.123 / 39.2051; Alpaca rechazaría (422) y el OMS registraría REJECTED; el riesgo calculado no corresponde al precio redondeado.
- **Causa raíz:** Precios derivados de barras/VWAP sin cuantizar.
- **Impacto técnico:** Rechazos evitables.
- **Impacto financiero:** Riesgo real distinto del aprobado tras redondeo manual.
- **Impacto operativo:** Ruido operativo.
- **Evidencia interna:** F17.
- **Evidencia externa:** https://docs.alpaca.markets/docs/orders-at-alpaca (sub-penny rechazado; stop al menos 0,01 bajo el precio base)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F17
- **Solución:** Función quantize_price(precio, lado) en recomendación y validación en validate_intent; recalcular risk_minor con los precios cuantizados.
- **Alternativas:** n/a
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** ninguna
- **Criterios de aceptación:** Ningún payload contiene sub-penny; stop <= entry-0.01.
- **Test de regresión:** Test de build_intent con precios sub-penny.

### QIE-AUD-410 — La verificación de la protección bracket depende de un comando manual ('recover') y de campos opcionales group_id/group_role no documentados para el WebSocket trade_updates ni para paper

- **Experto:** E04
- **Categoría:** Bracket / reconciliación de patas
- **Severidad:** P1
- **Estado:** probable
- **Confianza:** media: los campos existen en REST v2 desde el changelog del 2026-10-08 pero son opcionales; la página del WebSocket no los muestra; no se pudo verificar en paper sin contactar Alpaca
- **Ubicación:** qie-paper/bracket_reconciliation.py:38-58; qie-paper/trade_updates.py:70-82,99-105; qie-paper/execution.py:120-139; qie-paper/operator_cli.py:341-353
- **Fragmento:**

```python
or not isinstance(group_id, str) or not group_id.strip()
or payload.get("group_role") != "entry"
...
leg_identity = (... and isinstance(group_id, str) and bool(group_id)
                and group_role in {"take_profit", "stop_loss"})
```

- **Esperado:** La protección debe verificarse automáticamente justo tras el ACK y tras el fill de entrada, con fallback a identificar patas por type (limit/stop) y legs[] del padre si group_* faltan.
- **Real:** BRACKET_SYNC solo se escribe vía reconcile_bracket, llamado únicamente desde 'recover' manual; sin él los eventos de pata tumban el stream (QIE-AUD-401). Si paper/WebSocket no envían group_*, la verificación falla siempre (UNVERIFIED) y los cierres por pata no se registran; además RECONCILE se escribe antes de validar el snapshot (F14b).
- **Causa raíz:** Dependencia de una API recién añadida sin prueba de lectura en paper ni fallback.
- **Impacto técnico:** Protección no verificada y cierres no reconocidos.
- **Impacto financiero:** Posición cerrada que el OMS cree abierta (o viceversa).
- **Impacto operativo:** Bloqueo de nuevas órdenes por UNVERIFIED permanente; operación manual.
- **Evidencia interna:** F11, F14b; docs/contracts/paper-oms-v1.md cita el changelog.
- **Evidencia externa:** https://docs.alpaca.markets/us/changelog/2026-10-08-order-group-db02af7 (campos opcionales en Order/OrderLeg REST; WebSocket no mencionado; paper no mencionado); https://docs.alpaca.markets/docs/websocket-streaming (ejemplo de order sin group_*)
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F11, F14b
- **Solución:** Hacer una validación de solo lectura en paper (GET nested de una orden existente) y registrar el resultado como evidencia; invocar reconcile_bracket automáticamente tras ACK y tras fill; fallback por legs[]/type; validar antes de escribir RECONCILE.
- **Alternativas:** Polling REST nested cada pocos segundos mientras haya intent activo (simple y suficiente para 1 orden).
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** QIE-AUD-401
- **Criterios de aceptación:** Tras un fill de entrada, el estado PROTECTED se alcanza sin intervención en < 5 s en una prueba con fake broker; evidencia guardada del payload paper real.
- **Test de regresión:** Test con payload nested sin group_* usando fallback.

### QIE-AUD-411 — PROTECTION_ERROR se detecta pero no desencadena ninguna acción, y produce falsos positivos con entradas canceladas

- **Experto:** E04
- **Categoría:** Órdenes sin protección
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: F14, F18
- **Ubicación:** qie-paper/oms.py:506-517
- **Fragmento:**

```python
failed = {"canceled", "expired", "rejected", "stopped", "suspended"}
if any(leg.broker_status in failed for leg in legs):
    return "PROTECTION_ERROR"
return "PROTECTED"
```

- **Esperado:** Pata rechazada/expirada con posición abierta -> kill switch + cierre protector inmediato; entrada cancelada sin fill -> estado NO_POSITION, no error.
- **Real:** Solo cambia un campo de proyección; ninguna rutina actúa; entrada CANCELED con filled 0 -> PROTECTION_ERROR (ruido).
- **Causa raíz:** Proyección sin capa de reacción.
- **Impacto técnico:** Posición desnuda hasta revisión humana.
- **Impacto financiero:** Pérdida no acotada por stop.
- **Impacto operativo:** Alarmas falsas erosionan confianza.
- **Evidencia interna:** F14, F18.
- **Evidencia externa:** n/a
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F14, F18
- **Solución:** Reacción automática (activate_kill_switch + flatten) y condición de posición abierta en _bracket_status.
- **Alternativas:** Solo alertar (insuficiente).
- **Riesgo de la solución:** Medio (acción mutante automática).
- **Esfuerzo:** M
- **Dependencias:** QIE-AUD-402
- **Criterios de aceptación:** Pata rechazada con posición -> kill switch y orden de cierre en < 10 s (fake broker).
- **Test de regresión:** Test de reacción.

### QIE-AUD-412 — IEX + Alpaca Paper dan una sensación de realismo parcial: señales sobre un ~3-5 % del volumen, fills simulados contra NBBO sin cola, impacto, latencia ni mejora de precio

- **Experto:** E04
- **Categoría:** Microestructura / validez de paper
- **Severidad:** P2
- **Estado:** probable
- **Confianza:** media: documentación oficial de paper y de datos; cuota IEX de prensa sectorial; sin datos SIP para cuantificar
- **Ubicación:** qie-paper/alpaca_stream.py:10,43-49; qie-paper/preflight.py:189-190; docs/operations/alpaca-paper-runbook.md:61-67
- **Fragmento:**

```python
MARKET_URL = "wss://stream.data.alpaca.markets/v2/iex"
...
(item.data_health.feed == "IEX" and item.data_health.stream_connected, "DATA_FEED_UNHEALTHY"),
```

- **Esperado:** Diferenciar explícitamente precio de señal (IEX), precio de referencia (NBBO) y precio ejecutable; medir slippage y tasa de fill de paper contra quotes, y no extrapolar paper a real.
- **Real:** Las barras IEX solo contienen operaciones ejecutadas en IEX (OHLC más estrecho, minutos sin barra); paper llena cuando la orden es marketable contra NBBO, sin comprobar tamaño, sin cola para limits pasivas y sin slippage por latencia; el replay de investigación llena en aperturas de barra. Para 1 acción el impacto es despreciable, pero la cola/selección adversa de limits y los gaps a través del stop no se validan.
- **Causa raíz:** Coste cero de datos (solo IEX en plan Basic) y simulador paper simplificado.
- **Impacto técnico:** Métricas de ejecución de paper sesgadas (tasa de fill y precio).
- **Impacto financiero:** Expectativa neta sobreestimada si el edge depende de fills de limit pasivas.
- **Impacto operativo:** Riesgo de promover a real basándose en paper.
- **Evidencia interna:** Lectura del stream/preflight; runbook reconoce queue position como pendiente.
- **Evidencia externa:** https://docs.alpaca.markets/docs/paper-trading; https://docs.alpaca.markets/docs/about-market-data-api; https://docs.alpaca.markets/docs/real-time-stock-pricing-data; https://www.marketsmedia.com/iex-is-fastest-growing-equities-exchange/
- **Reproducción:** n/a (análisis documental)
- **Solución:** Registrar en cada fill: quote NBBO de Alpaca (si disponible) e IEX al envío y al fill; medir slippage vs decisión; tratar paper como prueba de integración, no de rentabilidad; en investigación modelar fill de limit solo con trade-through (precio < limit).
- **Alternativas:** Pagar SIP (contradice 0 EUR) o usar históricos SIP retrasados 15 min para validación ex post.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** M
- **Dependencias:** E05 (datos)
- **Criterios de aceptación:** Informe de 60 sesiones con slippage y fill-rate medidos frente a referencia.
- **Test de regresión:** n/a

### QIE-AUD-413 — El preflight no evalúa calidad de ejecución: ni spread/quote, ni distancia del límite al precio actual, ni halts/LULD, ni tick; y exige fractionable sin necesidad

- **Experto:** E04
- **Categoría:** Preflight / microestructura
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: lectura completa de preflight.py
- **Ubicación:** qie-paper/preflight.py:172-200
- **Fragmento:**

```python
(item.asset.active and item.asset.tradable and item.asset.fractionable
 and item.asset.asset_class == "us_equity", "ASSET_NOT_ELIGIBLE"),
```

- **Esperado:** Comprobar: quote reciente (edad, spread <= fracción de R), límite dentro de una banda del precio actual, ausencia de halt (LULD/regulatorio), precios cuantizados; no exigir fractionable para órdenes enteras.
- **Real:** Ninguna de esas comprobaciones existe; fractionable excluye activos válidos para bracket enteros.
- **Causa raíz:** Preflight centrado en estado de cuenta, no en mercado.
- **Impacto técnico:** Envíos en condiciones no ejecutables.
- **Impacto financiero:** Costes de spread hasta varios % de R en valores poco líquidos.
- **Impacto operativo:** Rechazos/fills tardíos.
- **Evidencia interna:** Lectura.
- **Evidencia externa:** https://www.luldplan.com/; https://docs.alpaca.markets/docs/orders-at-alpaca
- **Reproducción:** n/a
- **Solución:** Añadir checks de quote/spread/halt/banda y eliminar el requisito fractionable.
- **Alternativas:** n/a
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** QIE-AUD-409
- **Criterios de aceptación:** Preflight NOT_READY con spread > 10 % de R o símbolo en pausa LULD.
- **Test de regresión:** Tests de preflight con quote ancho y halt.

### QIE-AUD-414 — La latencia humana de aprobación (permiso hasta 300-900 s) y el límite fijo de decisión no se reconcilian con el mercado

- **Experto:** E04
- **Categoría:** Latencia / slippage
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: lectura de create_owner_permit y build_intent
- **Ubicación:** qie-paper/oms.py:149-163,209-219
- **Fragmento:**

```python
if (... or not 1 <= ttl_seconds <= 900):
    raise OmsError("owner permit TTL is invalid")
```

- **Esperado:** Al enviar, revalidar que el último precio/quote sigue dentro de una banda del precio de decisión y que la geometría stop/target sigue teniendo sentido; abortar si no.
- **Real:** El límite, stop y target se fijan en decision_at y se envían hasta minutos después sin comprobar el precio actual.
- **Causa raíz:** Human-in-the-loop sin revalidación de mercado.
- **Impacto técnico:** Envíos obsoletos.
- **Impacto financiero:** Selección adversa y R efectivo distinto del aprobado.
- **Impacto operativo:** Fills inesperados.
- **Evidencia interna:** Lectura.
- **Evidencia externa:** n/a
- **Reproducción:** n/a
- **Solución:** Check de banda de precio en submit_once con quote fresca.
- **Alternativas:** Reducir TTL.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** QIE-AUD-413
- **Criterios de aceptación:** submit_once rechaza si |precio actual - entrada| > umbral.
- **Test de regresión:** Test con quote desplazada.

### QIE-AUD-415 — Legacy trader-broker: etiqueta 'PAPER' por defecto independiente de la cuenta real, sin client_order_id ni reconciliación de 'failed', flatten con ventana sin protección

- **Experto:** E04
- **Categoría:** Legacy / ejecución vía MCP
- **Severidad:** P2
- **Estado:** confirmado
- **Confianza:** alta: lectura completa de ticket.py y SKILL.md
- **Ubicación:** trader-broker/ticket.py:45-48,368-371,555-583,600-641; trader-broker/SKILL.md:150-172
- **Fragmento:**

```python
paper = cfg.get("paper", True)
acct = "PAPER account" if paper else "LIVE ACCOUNT, REAL MONEY"
```

- **Esperado:** La etiqueta de cuenta debe provenir del broker (get_account) y cada orden llevar client_order_id determinista; un 'failed' debe reconciliarse antes de reintentar.
- **Real:** Si config.json no tiene 'paper', el ticket dice PAPER aunque el MCP esté en live (ALPACA_PAPER_TRADE controla la cuenta real); sin client_order_id, un timeout del MCP seguido de nuevo intento puede duplicar; flatten cancela patas y luego envía market (posición sin stop entre ambos pasos).
- **Causa raíz:** Herramienta heredada desacoplada del broker.
- **Impacto técnico:** Duplicados posibles; etiqueta engañosa.
- **Impacto financiero:** Riesgo de dinero real si el MCP está en live.
- **Impacto operativo:** Confusión entre QIE y legacy.
- **Evidencia interna:** Lectura.
- **Evidencia externa:** n/a
- **Reproducción:** n/a
- **Solución:** Retirar trader-broker del flujo QIE o añadir client_order_id y verificación de cuenta; documentar que no forma parte de QIE.
- **Alternativas:** Eliminar el skill.
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** decisión de producto (E10)
- **Criterios de aceptación:** Ningún ticket muestra PAPER sin confirmación del endpoint.
- **Test de regresión:** Test de render con config sin 'paper'.

### QIE-AUD-416 — Aplicación de trade_updates no atómica y coste O(n^2) por verificación de cadena en cada append

- **Experto:** E04
- **Categoría:** Integridad / rendimiento
- **Severidad:** P3
- **Estado:** confirmado
- **Confianza:** alta: F07 (RECONCILE escrito antes del rechazo)
- **Ubicación:** qie-paper/trade_updates.py:119-127; qie-paper/oms.py:342-344
- **Fragmento:**

```python
oms_module.reconcile(...)
if update.event in {"partial_fill", "fill"}:
    oms_module.record_fill(...)
```

- **Esperado:** Un evento de broker se aplica en una única transacción.
- **Real:** RECONCILE y FILL en transacciones separadas; cada append re-verifica toda la cadena.
- **Causa raíz:** API de OMS por evento individual.
- **Impacto técnico:** Escrituras parciales.
- **Impacto financiero:** Ninguno directo.
- **Impacto operativo:** Crecimiento de latencia con el historial.
- **Evidencia interna:** F07.
- **Evidencia externa:** n/a
- **Reproducción:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F07
- **Solución:** apply_update() transaccional en OMS; verificación incremental del head.
- **Alternativas:** n/a
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** ninguna
- **Criterios de aceptación:** Un fallo en record_fill no deja RECONCILE huérfano.
- **Test de regresión:** Test de atomicidad.

### QIE-AUD-417 — Stream de mercado: solo canal 'bars' IEX, sin 'updatedBars' ni barras en minutos sin operaciones IEX, lo que genera huecos y reparaciones constantes en símbolos poco negociados en IEX

- **Experto:** E04
- **Categoría:** Datos en tiempo real / microestructura
- **Severidad:** P3
- **Estado:** probable
- **Confianza:** media: docs de Alpaca sobre barras; no se midió en vivo
- **Ubicación:** qie-paper/alpaca_stream.py:43-49,83-88; qie-paper/stream_service.py:49-61
- **Fragmento:**

```python
return json.dumps({"action": "subscribe", "bars": list(symbols)}, ...)
```

- **Esperado:** Distinguir 'minuto sin operaciones IEX' de 'hueco de transporte' y aplicar barras corregidas por operaciones tardías.
- **Real:** Cada minuto sin operación IEX se trata como hueco a reparar por REST; las barras corregidas de las :30 no se suscriben.
- **Causa raíz:** Supuesto de barra por minuto propio de SIP.
- **Impacto técnico:** Falsos huecos; uso de API.
- **Impacto financiero:** n/a
- **Impacto operativo:** DATA_GAPS_OPEN bloquea el preflight en símbolos ilíquidos en IEX.
- **Evidencia interna:** Lectura.
- **Evidencia externa:** https://docs.alpaca.markets/docs/real-time-stock-pricing-data
- **Reproducción:** n/a
- **Solución:** Suscribir updatedBars y tratar ausencia de barra como 'sin operaciones' cuando el REST lo confirme.
- **Alternativas:** n/a
- **Riesgo de la solución:** Bajo.
- **Esfuerzo:** S
- **Dependencias:** E05
- **Criterios de aceptación:** Sin falsos huecos en minutos sin trades IEX.
- **Test de regresión:** Test de supervisor con minuto sin barra.

## 7. Pruebas ejecutadas

| Comando | Resultado | Duración |
|---|---|---|
| `python3 -m pytest -q -p no:cacheprovider` (10 tests del ámbito) | 55 passed, 4 subtests | 2,3 s |
| `python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py` | 18 escenarios ejecutados, 0 errores de arnés; resultados en §4 | 2,0 s |
| `grep -rn 'submit_once\|flatten\|close_position\|record_settlement'` | Sin llamadores productivos | — |

No hice ninguna llamada a Alpaca ni a otro servicio externo desde la shell.

## 8. Investigación externa

| Nivel | Fuente | Afirmación | Limitaciones |
|---|---|---|---|
| A | https://docs.alpaca.markets/docs/orders-at-alpaca (consultado 2026-12-03) | Bracket: TIF day/gtc, extended_hours no soportado, patas activas tras fill completo, cancelación de una cancela el grupo, regla stop >= 0,01 bajo precio base, sub-penny rechazado, semántica day (cancelada tras la subasta de cierre), lista de estados. | No menciona 'held' ni group_id/group_role. |
| A | https://docs.alpaca.markets/docs/websocket-streaming (consultado 2026-12-03) | Lista de eventos trade_updates (15), campos qty/price por evento y position_qty, binary frames en paper, formatos auth/listen. | No documenta replay tras reconexión; ejemplo de order sin group_*. |
| A | https://docs.alpaca.markets/docs/paper-trading (consultado 2026-12-03) | Fills paper contra NBBO cuando la orden es marketable, sin comprobar tamaño, parciales aleatorios 10 %, no simula impacto, slippage por latencia, cola, mejora de precio, tasas ni dividendos; cuentas paper solo IEX. | No dice qué feed de quotes usa para fills. |
| A | https://docs.alpaca.markets/reference/deleteorderbyorderid (consultado 2026-12-03) | DELETE: 422 si no cancelable, 'otherwise accepted with return status 204'. | No afirma que 204 implique cancelada. |
| A | https://docs.alpaca.markets/reference/postorder (consultado 2026-12-03) | client_order_id <= 128 caracteres; TIF y order_class; 403/422. | 429 y unicidad estricta no documentadas en la página. |
| A | https://docs.alpaca.markets/us/changelog/2026-10-08-order-group-db02af7 (2026-10-08) | group_id/group_role añadidos como campos opcionales en Order/OrderLeg (REST v2 y SSE Broker). | No menciona WebSocket trade_updates ni paper. |
| A | https://docs.alpaca.markets/reference/getorderbyorderid (consultado 2026-12-03) | nested=true agrupa patas en legs. | Esquema de respuesta no renderizado. |
| A | https://docs.alpaca.markets/docs/about-market-data-api (consultado 2026-12-03) | Plan Basic: tiempo real solo IEX; histórico con restricción de últimos 15 min; 30 símbolos WebSocket; 200 req/min histórico. | No da cuota de IEX. |
| A | https://docs.alpaca.markets/docs/real-time-stock-pricing-data (consultado 2026-12-03) | Barras emitidas tras cada minuto; barras actualizadas a la media hora por operaciones tardías. | No dice si hay barras sin operaciones. |
| A | https://www.luldplan.com/ (consultado 2026-12-03) | Bandas 5 %/10 % (Tier1/Tier2 > 3 USD), limit state 15 s, pausa de 5 min, bandas dobladas en los últimos 25 min. | Resumen; no el texto completo del plan. |
| C | https://www.marketsmedia.com/iex-is-fastest-growing-equities-exchange/ (2026-11-05) | Cuota de IEX en renta variable: 2,75 % (julio 2025) a >5 % (2ª quincena oct. 2026). | Prensa sectorial; no precisa si es volumen total o mostrado. |
| A | https://docs.alpaca.markets/docs/trading-api (consultado 2026-12-03) | Ninguna afirmación útil sobre rate limits o idempotencia del Trading API. | Sin datos de 429. |

Discrepancias encontradas:

- El contrato `paper-oms-v1.md` asume que `group_id`/`group_role` llegan por el WebSocket. El changelog oficial solo los documenta para REST v2 y SSE (Broker), como campos opcionales, y el ejemplo del WebSocket no los incluye.
- No pude confirmar la regla de Reg NMS 612 en la fuente primaria de la SEC. Lo que cito es la regla de sub-penny tal como la documenta Alpaca.

## 9. Reglas y controles (resumen; detalle en `_work/rules-E04.json`)

| ID | Control | Valor | Recomendación |
|---|---|---|---|
| R-E04-01 | client_order_id determinista derivado del intent | qie- + sha256(core)[:28] | KEEP |
| R-E04-02 | Timeout tras POST => SUBMISSION_UNKNOWN, nunca reenviar | solo TimeoutError/socket.timeout/ConnectionError | IMPROVE |
| R-E04-03 | 4xx en POST => REJECTED definitivo | 400-499 incl. 429/408 | IMPROVE |
| R-E04-04 | Preflight fresco <= 10 s antes del envío | 10 s | KEEP |
| R-E04-05 | Frescura de snapshots: cuenta 30 s, activo 300 s, reloj 10 s, datos max_age (90 s en dry-run) | 30/300/10/90 s | KEEP |
| R-E04-06 | Permiso del propietario con TTL | 300 s por defecto, 1-900 s | IMPROVE |
| R-E04-07 | Geometría stop < entrada < target y cantidad entera >= 1 | estricto | IMPROVE |
| R-E04-08 | risk_minor <= 100 (1 EUR) y notional_minor <= 5000 (50 EUR) | 100 / 5000 | KEEP |
| R-E04-09 | Agregado de reservas <= 200 riesgo y <= 16000 nocional | 200 / 16000 minor | IMPROVE |
| R-E04-10 | Bracket limit DAY, extended_hours=false, regular hours | day/false | ADD |
| R-E04-11 | Una sola posición/orden: open_order_count == 0 y posiciones == 0 | 0 | KEEP |
| R-E04-12 | Activo fractionable requerido | true | REMOVE |
| R-E04-13 | Feed IEX y stream conectado | IEX | KEEP |
| R-E04-14 | Reintentos WebSocket: backoff 2^n hasta 60 s, presupuesto 5 fallos sin reset | 5 | IMPROVE |
| R-E04-15 | Heartbeat ping/pong con timeout del socket (10 s) | 10 s | KEEP |
| R-E04-16 | Recovery: PREPARED/CANCELED/REJECTED terminales | 3 estados | REPLACE |
| R-E04-17 | Cancelación solo de entrada ACKNOWLEDGED sin fills | ACK y filled 0 | IMPROVE |
| R-E04-18 | Dedupe global de execution_id (índice único) | único | KEEP |
| R-E04-19 | Cancelación de entrada al expirar la recomendación | n/a | ADD |
| R-E04-20 | Check de spread/quote/banda de precio/halt antes de enviar | n/a | ADD |

## 10. Recomendaciones priorizadas

1. **BLOCK:** no cablear el envío paper hasta cerrar 400, 401, 402, 404, 405 y 410.
2. **REPLACE:** sustituir la cancelación "firme" por un estado CANCEL_REQUESTED y aceptar fills posteriores (400).
3. **IMPROVE:** volver tolerante el bucle de trade_updates. Los eventos ajenos o desconocidos se ignoran y se registran; tras cada reconexión se hace una reconciliación REST. Como alternativa, polling REST cada 2-5 s mientras haya un intent activo (401).
4. **ADD:** añadir un supervisor de ciclo de vida que cancele la entrada al expirar la recomendación, haga flatten a T-10 min del cierre y reaccione ante PROTECTION_ERROR (402, 411).
5. **IMPROVE:** tomar cantidades y precios del broker como fuente de verdad, y liquidar cada cierre en el risk ledger (405).
6. **ADD:** verificación automática del bracket tras el ACK y tras el fill, con fallback sin `group_*`. Antes, una lectura paper de solo lectura que demuestre qué campos llegan (410).
7. **IMPROVE:** clasificar todos los fallos ambiguos de transporte como SUBMISSION_UNKNOWN, aislar la recuperación por intent y añadir los estados NOT_FOUND y ABANDONED (403, 407).
8. **ADD:** checks de mercado en el preflight (quote, spread frente a R, banda de precio, halt), cuantización de precios a tick y eliminación del requisito `fractionable` (409, 413, 414).
9. **INVESTIGATE:** registrar la quote al enviar y al llenar, y medir slippage y tasa de fill en las 60 sesiones paper. Tratar Paper como prueba de integración y no como evidencia de rentabilidad (412).
10. **REMOVE/aislar:** separar `trader-broker` del flujo QIE o endurecerlo con `client_order_id` y una verificación real de la cuenta (415).

## 11. Incertidumbres residuales

- No se ha verificado si Alpaca Paper y el WebSocket `trade_updates` envían `group_id`/`group_role`. Requiere una lectura autorizada de solo lectura.
- No se ha medido el comportamiento real de Alpaca ante un `client_order_id` duplicado (código y mensaje), ni tras 429 o 5xx.
- La documentación no aclara si Alpaca reenvía eventos tras una reconexión. He asumido que no.
- La cuota de IEX procede de prensa sectorial (nivel C) y no del propio IEX.
- No he medido spreads, cola ni slippage reales: no hay datos SIP ni ejecuciones reales.
- No he revisado `recommendation.py`.
