# 17 — Handoff de desarrollo

Este documento está pensado para que otro agente implemente las correcciones sin repetir la investigación. Cada entrada procede del hallazgo original, en formato completo, dentro de `findings.json`. El orden sigue la hoja de ruta (`16-improvement-roadmap.md`). El código de referencia es el del commit `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7`; los números de línea se refieren a ese commit.

## Reglas para quien implemente

1. **No modificar las restricciones aprobadas** (1/2/3/6/10/20 EUR, 80/25/50 %, 4 posiciones, 1 acción, long-only, sin overnight, live prohibido). Cualquier cambio de política, como un nocional ficticio en paper (F3), requiere la aprobación escrita del propietario en un ADR nuevo.
2. **Orden obligatorio:** la Fase A completa antes de cablear el envío (QIE-AUD-404 / roadmap C5). No cablear el envío como «primer paso para probar».
3. **No usar el holdout oficial** en el desarrollo de B1, B2 ni B3. El protocolo de B3 debe preregistrarse en `docs/research/` antes de ejecutarse.
4. **Cada corrección lleva su test de regresión** (indicado abajo) y debe dejar la suite en verde. Los dos fallos actuales de `tests/test_repo.py` se resuelven en E1, reescribiendo ese test para la estructura de QIE.
5. Los scripts de `docs/audit/multidisciplinary/scripts/` reproducen cada defecto y sirven como pruebas de aceptación. Ejecútalos antes y después de cada cambio con `python3 -I scripts/<script>.py`.

## Contratos que hay que crear o actualizar

| Contrato | Acción | Motivo |
|---|---|---|
| `docs/contracts/backtest-v1.md` → `backtest-v2.md` | Nuevo | Horizonte único (A2), fills limit honestos y costes por operación (B1) |
| `docs/contracts/certification-gates-v1.md` → `v2` | Nuevo | Test agregado fuera de muestra, alpha corregido, holdout por periodo, stress de costes separado (B2) |
| `docs/contracts/risk-gateway-v1.md` | Actualizar | Punto de invocación obligatorio en `paper_orchestrator.prepare` y prohibición de literales de veredicto (A3) |
| `docs/contracts/paper-oms-v1.md` | Actualizar | `PENDING_CANCEL`, UNKNOWN ante POST ambiguo, cierre intradía y liquidación al ledger (A4, A5, C3) |
| `docs/contracts/sizing-v1.md` | Actualizar | Presupuesto restante, costes y colchón de gap (A6) |
| Nuevo `docs/contracts/owner-permit-v2.md` | Nuevo | HMAC, nonce de un solo uso y almacenamiento independiente (A8) |
| Nuevo `docs/contracts/catalyst-evidence-v1.md` | Nuevo | Fuente EDGAR y halts point-in-time (B5) |
| `docs/adr/0001` | Actualizar | Retirar el «asynchronous qualitative analysis» o especificarlo; declarar la eliminación del plugin heredado (A1) |

## Dependencias entre correcciones

```mermaid
graph LR
  A1[A1 retirar plugin] --> E1[E1 limpiar heredado]
  A2[A2 horizonte único] --> A4[A4 cierre intradía] --> A5[A5 liquidaciones] --> A6[A6 presupuesto]
  A2 --> A10[A10 certificar recalculado] --> B2
  A2 --> B1[B1 simulador] --> B2[B2 certificación] --> B3[B3 experimento real]
  A3[A3 gateway] --> C5
  A6 --> C5[C5 cablear envío]
  A7[A7 panel] --> C5
  A8[A8 permiso HMAC] --> C5
  A9[A9 kill switch] --> C5
  B3 -->|positivo| C1[C1 señal en vivo] --> C5
  C2[C2 stream] --> C5
  C3[C3 ciclo de orden] --> C5
  C4[C4 transacciones] --> C5
```

## Detalle por clúster (orden de implementación)

### C06 — Ruta heredada LLM→Alpaca MCP publicada como plugin, fuera de todos los controles de QIE y capaz de operar en real

Severidad comité: **P1** · Estado: confirmado · Fase: A · Revisores: E02, E06, E07, E08, E09

#### QIE-AUD-604 (P1, confirmado) — Camino heredado trader-budget/trader-risk/trader-broker permite órdenes (incluso live) fuera del Risk Gateway QIE con límites en USD 50/150/75 %

- **Archivos/líneas:** `trader-risk/check.py:71-78,416-417; trader-budget/size.py:62-85; trader-budget/config.example.json; trader-broker/SKILL.md:20-31,196-206; trader-broker/claude_desktop_config.example.json`
- **Cambio necesario:** Retirar o archivar trader-broker/trader-budget/trader-risk check.py del árbol QIE, o forzar sus defaults a la política QIE y convertir 'paper': false en BLOCK; documentar que no se use la misma cuenta Alpaca.
- **Dependencias:** Decisión del propietario.
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo (código heredado no usado por QIE)
- **Criterios de aceptación:** No existe en el árbol QIE ningún camino que genere órdenes con límites distintos a ADR-0003; test que falla si 'paper': false no bloquea.
- **Test de regresión:** Test de repo: check.py con paper=false => BLOCK; defaults == policy.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T13)

#### QIE-AUD-705 (P1, confirmado) — Rutas paralelas heredadas: el plugin publicado (.claude-plugin) sigue siendo day-trader-skill con un ejecutor de ordenes via Alpaca MCP (paper por defecto, live por configuracion) que no pasa por ninguno de los controles QIE

- **Archivos/líneas:** `.claude-plugin/plugin.json:1-21; .claude-plugin/marketplace.json:1-18; trader-broker/SKILL.md:58-112,199-206; trader-broker/ticket.py:1-34,366-371; README.md:1-30`
- **Cambio necesario:** Retirar .claude-plugin y trader-broker/trader-entry/trader-alerts del arbol activo (moverlos a legacy/ o a otro repo), conservando solo fixtures y conceptos citados en ADR-0001.
- **Dependencias:** E09 (seguridad), E10 (producto)
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo (no hay dependencias desde qie-*).
- **Criterios de aceptación:** plugin.json eliminado o renombrado a QIE sin skills de ejecucion; grep 'place_stock_order' sin resultados fuera de legacy/.
- **Test de regresión:** test_repo actualizado para reflejar el arbol QIE.
- **Reproducción actual:** cat .claude-plugin/plugin.json; grep -n 'LIVE ACCOUNT' trader-broker/ticket.py

#### QIE-AUD-800 (P1, confirmado) — La ruta LLM heredada (trader-broker SKILL.md + Alpaca MCP place_stock_order) sigue publicada como plugin activo y elude el Risk Gateway, reservas, OMS y límites de QIE

- **Archivos/líneas:** `.claude-plugin/plugin.json:22; .claude-plugin/marketplace.json:9-17; trader-broker/SKILL.md:180-189,231-246,296-307,365-368; trader-budget/SKILL.md:228-237; docs/adr/0001-qie-architecture-and-scope.md:75,93,123`
- **Cambio necesario:** Retirar .claude-plugin/ del árbol de QIE (o moverlo con los SKILL.md a archive/legacy-day-trader-skill/ sin manifiesto), y eliminar de los SKILL.md toda instrucción de uso de herramientas de órdenes. Si se conserva algún skill de lectura, que no mencione ni requiera herramientas de broker. Añadir test que falle si existe un manifiesto de plugin o un SKILL.md con 'place_stock_order'.
- **Dependencias:** Decisión del propietario sobre el destino del código heredado (ADR nuevo o enmienda a ADR-0001).
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo; tests/test_repo.py asume la estructura heredada y habrá que actualizarlo (cambio de test aprobado por el propietario).
- **Criterios de aceptación:** No existe manifiesto de plugin ni SKILL.md que referencie herramientas de órdenes; la única ruta de envío es qie-paper con gateway y autorización one-use.
- **Test de regresión:** Test de repo: ningún archivo bajo control de versiones contiene 'place_stock_order' fuera de archive/ y no existe .claude-plugin/ en la raíz.
- **Reproducción actual:** grep -n '"skills"' .claude-plugin/plugin.json; grep -n 'place_stock_order' trader-*/SKILL.md; grep -n 'default 50\|(150)' trader-budget/SKILL.md

#### QIE-AUD-801 (P1, confirmado) — Inyección de prompt indirecta: titulares, 8-K/EX-99 y PDFs de PTR llegan sin delimitar a un LLM que tiene herramientas de órdenes; la 'yes' de ticket.py la afirma el propio agente

- **Archivos/líneas:** `trader-news/news.py:241-255,449-469,527-531; trader-news/SKILL.md:46-48,64-73; trader-analyst/SKILL.md:150-152,187-188; trader-pelosi/SKILL.md:91-92,125-133; trader-pelosi/ptr.py:389-393; trader-broker/ticket.py:279-311; trader-broker/SKILL.md:302-307`
- **Cambio necesario:** 1) Retirar la ruta LLM->broker (QIE-AUD-800). 2) Si se conserva algún resumen por LLM, ejecutarlo en un contexto sin herramientas de escritura/órdenes, con el texto externo envuelto en delimitadores y escapado (sin saltos de línea, longitud máxima, solo dominios permitidos para enlaces). 3) Ninguna salida de LLM puede producir OrderIntent, cambiar estado de catalizador ni autorizar (ya exigido por ADR-0001:93). 4) La aprobación vive solo en qie-paper (operator_access / autorización one-use).
- **Dependencias:** QIE-AUD-800
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** El probe E08 N1/N2/P1 pasa (texto saneado y marcado); no existe herramienta de órdenes en ningún contexto que lea contenido externo; B1 deja de aplicar porque la aprobación no depende de un string del agente.
- **Test de regresión:** Convertir E08_injection_probe.py en tests: título con \n, '!' inicial y URL no permitida; PTR con instrucciones en la descripción.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E08_injection_probe.py

#### QIE-AUD-905 (P1, confirmado) — Ruta legacy capaz de operar en real: trader-broker documenta el servidor MCP oficial de Alpaca vía `uvx alpaca-mcp-server` sin fijar versión, con paper/live decidido por ALPACA_PAPER_TRADE

- **Archivos/líneas:** `trader-broker/SKILL.md:60-110,140; trader-broker/claude_desktop_config.example.json:1-14`
- **Cambio necesario:** Retirar o archivar trader-broker de la distribución QIE; si se conserva, fijar versión+hash (uvx alpaca-mcp-server==X --with-hashes), forzar ALPACA_PAPER_TRADE=true y documentar que live está prohibido; bloquear herramientas de órdenes del MCP.
- **Dependencias:** Decisión de producto (E10)
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** No existe en el repo ninguna instrucción o configuración que permita live; dependencias fijadas.
- **Test de regresión:** Test de repo que falle si aparece 'ALPACA_PAPER_TRADE' distinto de true o uvx sin versión.
- **Reproducción actual:** grep -n 'ALPACA_PAPER_TRADE\|uvx' trader-broker/SKILL.md trader-broker/claude_desktop_config.example.json

#### QIE-AUD-213 (P2, confirmado) — Dos flujos operativos paralelos e incoherentes (trader-* con Yahoo vs QIE con Alpaca IEX) y textos del legado que admiten 'going live' contra la prohibicion de QIE

- **Archivos/líneas:** `trader-entry/SKILL.md (Safety); trader-exit/SKILL.md (Safety); trader-scanner/SKILL.md (Safety); trader-entry/entry.py:42-44; trader-scanner/scan.py:28-51`
- **Cambio necesario:** Marcar trader-* como legado educativo fuera del perimetro QIE (o retirarlo del repo operativo) y alinear los textos de seguridad con la prohibicion; portar a QIE solo las ideas utiles (flat-by, ventana horaria, invalidacion).
- **Dependencias:** 
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Ningun SKILL.md menciona live como opcion; README/indice declara el legado fuera de QIE.
- **Test de regresión:** test_repo: busqueda de 'Going live' en SKILL.md falla.
- **Reproducción actual:** grep -rn "trader-entry\|entry\.py\|exit\.py\|scan\.py" qie-paper qie-research  (sin resultados)


### C02 — El Risk Gateway nunca se invoca: PASS_RESEARCH codificado en paper_orchestrator.py:123

Severidad comité: **P0** · Estado: confirmado · Fase: A · Revisores: E06, E07, coordinador

#### QIE-AUD-600 (P0, confirmado) — El Risk Gateway no se invoca en el camino recomendación->OMS: el veredicto PASS_RESEARCH está codificado

- **Archivos/líneas:** `qie-paper/paper_orchestrator.py:94-134 (literal en :123); trader-risk/gateway.py:134-190; docs/adr/0004-paper-program-authorization.md:21-23; docs/contracts/risk-gateway-v1.md:44-46,80-99`
- **Cambio necesario:** Invocar gateway.evaluate() dentro de prepare() con un RiskSnapshot construido a partir de la cotización del stream (bid/ask, event/received time) y del ledger; usar decision.snapshot_hash como risk_decision_hash; abortar si verdict != PASS_RESEARCH/PASS_PAPER; ampliar el gateway con límites agregados (abierto, diario restante, exposición, posiciones) y rechazar SHORT.
- **Dependencias:** Snapshot de cotización del stream; QIE-AUD-601 (ledger); QIE-AUD-603.
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: cambia la firma de prepare() y los tests de orquestación; puede bloquear dry-runs actuales que hoy pasan sin cotización.
- **Criterios de aceptación:** Ningún literal de veredicto en código productivo; build_card rechaza risk_decision_hash que no corresponda a un GatewayDecision verificable; test: kill switch, cotización > TTL, precio <= stop, SHORT -> card NO_TRADE/BLOCK.
- **Test de regresión:** Test de integración prepare() con gateway real y casos adversariales del contrato (matriz mínima risk-gateway-v1.md:124-134).
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T01)

#### QIE-AUD-706 (P2, confirmado) — Codigo heredado huerfano que duplica componentes QIE: trader-risk/gateway.py y trader-risk/reservations.py (1.175 lineas) solo se usan desde tests; dos modelos de reserva, dos sizing, dos operator_cli

- **Archivos/líneas:** `trader-risk/gateway.py:1-190; trader-risk/reservations.py:1-985; qie-paper/reservations.py:1-218; trader-budget/size.py:305-415 vs qie-research/sizing.py:130-250`
- **Cambio necesario:** Decidir una sola implementacion: o integrar gateway.evaluate como paso obligatorio antes de reserve() en paper_orchestrator.prepare, o eliminarlo; mover SQLiteReservationStore a legacy si no se usa. Ver tabla KEEP/ENCAPSULATE/REPLACE/REMOVE en 09-software-architecture.md.
- **Dependencias:** E06 (riesgo)
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: tocar el camino de riesgo requiere re-certificar tests.
- **Criterios de aceptación:** Cada control de riesgo listado en docs/contracts tiene exactamente una implementacion invocada desde la ruta paper.
- **Test de regresión:** Test de arquitectura que falla si un modulo productivo no es alcanzable desde un punto de entrada.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E07_structure.py /home/claude/qie-trading /tmp/qie-audit-E07/structure.json


### C01 — El replay certifica una estrategia de 10-15 min distinta de la que ejecutaría el paper (bracket day sin salida por tiempo)

Severidad comité: **P0** · Estado: confirmado · Fase: A · Revisores: E01, E02, E03, coordinador

#### QIE-AUD-100 (P0, confirmado) — El replay certifica una estrategia de 5-10 minutos que no es la que ejecuta el paper: la expiración de la señal se usa como horizonte máximo de tenencia

- **Archivos/líneas:** `qie-research/replay_pipeline.py:199-209; qie-research/backtest.py:315-321,350-356,373-377; qie-research/strategies.py:63,70,77,170; qie-paper/oms.py:230-244`
- **Cambio necesario:** Separar en el contrato de señal entry_valid_until y max_holding/flat_by (p. ej. 15:55 ET, heredado de trader-exit); el backtest debe cerrar solo por stop/target/flat_by; el paper debe implementar el mismo flat_by. Versionar estrategias (v2) y nueva hipótesis preregistrada.
- **Dependencias:** E04 (semántica bracket Alpaca), E06 (cierre EOD), E03 (registro de hipótesis)
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: cambia todas las métricas; exige regenerar resultados y nuevo registro de experimentos (no reutilizar holdout).
- **Criterios de aceptación:** Para la misma señal, el resultado del backtest y el de una simulación del flujo paper coinciden; test que demuestre que una posición ejecutada puede alcanzar el target más allá de expires_at y se cierra en flat_by.
- **Test de regresión:** Test de regresión: señal ORB sintética con tendencia posterior -> reason TARGET tras expires_at; y posición abierta a flat_by -> cierre FLAT_BY.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_replay_horizon.py ; python3 -I docs/audit/multidisciplinary/scripts/E01_synthetic_pipeline.py 60 7

#### QIE-AUD-200 (P1, confirmado) — La replay de investigacion cierra cada operacion en la caducidad de la senal (ORB: <=2 barras, ~10 min)

- **Archivos/líneas:** `qie-research/backtest.py:311-321,351-357; qie-research/replay_pipeline.py:199-209; qie-research/strategies.py:58-77,170`
- **Cambio necesario:** Separar en TradePlan entry_expires_at (ventana de entrada = TTL de la senal) y exit_by (cierre por tiempo de la posicion, p. ej. min(15:55 ET, cierre-5 min), o un time-stop por estrategia justificado). Aplicar el mismo exit_by en el paper.
- **Dependencias:** QIE-AUD-201 (flat-by en paper)
- **Esfuerzo:** M · **Riesgo del cambio:** Cambia todos los resultados historicos; obliga a recertificar. Riesgo bajo de implementacion.
- **Criterios de aceptación:** Una operacion ORB que no toca stop ni objetivo se cierra en exit_by y no en expires_at; tests muestran que la entrada solo se permite antes de entry_expires_at.
- **Test de regresión:** test_qie_backtest: plan con entry_expires_at=+15 min y exit_by=15:55 -> la posicion sobrevive a +15 min; paridad research/paper sobre el mismo exit_by.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E02_strategy_timing_rules.py  (claves C_replay_holding y D_monte_carlo_expiry)

#### QIE-AUD-308 (P1, probable) — La expiración de la señal (10-15 min) actúa como time-stop de la posición; el precio de salida usa el cierre de una barra que termina después de exit_at

- **Archivos/líneas:** `qie-research/backtest.py:350-377; qie-research/strategies.py:62-76,170`
- **Cambio necesario:** Separar order_expires_at de position_time_stop y alinear con la orden de paper; precio de salida en expiry = open de la barra que comienza en expiry.
- **Dependencias:** E04
- **Esfuerzo:** S · **Riesgo del cambio:** Cambia todos los resultados (requiere nuevo experimento).
- **Criterios de aceptación:** Test: posición abierta tras expiry de orden sigue viva hasta stop/target/EOD si así opera paper.
- **Test de regresión:** Test de horizonte.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E03_intrabar.py --out /tmp/qie-audit-E03/intrabar.json


### C03 — Sin cierre intradía ni cancelación al expirar: posición puede quedar overnight y sin stop

Severidad comité: **P1** · Estado: confirmado · Fase: A · Revisores: E02, E04, E06

#### QIE-AUD-201 (P1, probable) — El camino paper no tiene cierre por tiempo: bracket 'day' sin flat-by; las patas pueden expirar al cierre dejando la posicion overnight

- **Archivos/líneas:** `qie-paper/oms.py:232-245; qie-paper/execution.py:142-157; qie-paper/operator_cli.py:354-365; qie-research/policy.py:92,156`
- **Cambio necesario:** Supervisor de fin de sesion: a exit_by cancelar patas abiertas y enviar venta a mercado/limit marketable del filled_quantity, con reconciliacion; cancelar automaticamente la entrada no llenada en entry_expires_at; bloquear nuevas entradas si no hay supervisor activo. Verificar en paper el comportamiento real de las patas con TIF day.
- **Dependencias:** QIE-AUD-200
- **Esfuerzo:** M · **Riesgo del cambio:** Introduce un nuevo envio de orden (venta): requiere idempotencia y reconciliacion como el resto del OMS.
- **Criterios de aceptación:** Ninguna posicion paper existe a las 15:56 ET en 60 sesiones; registro de auditoria de cada flatten; test de recuperacion si el proceso cae a las 15:50.
- **Test de regresión:** Test con reloj simulado: posicion abierta a 15:55 -> se emite exactamente una orden de cierre y se cancelan las patas; entrada no llenada a expires_at -> cancelada.
- **Reproducción actual:** grep -rn "flatten\|close_position\|flat_by\|liquidat" qie-paper  (sin resultados)

#### QIE-AUD-402 (P1, confirmado) — Sin cancelación al expirar la recomendación ni cierre de fin de día: la entrada limit DAY vive hasta el cierre y las patas DAY expiran dejando posición overnight sin protección

- **Archivos/líneas:** `qie-paper/oms.py:230-244; qie-paper/preflight.py:187; qie-paper/execution.py:142-157 (única cancelación, manual vía operator_cli.py:354-366)`
- **Cambio necesario:** Supervisor de órdenes: cancelar entrada no llenada en expires_at (con confirmación por GET), y a T-10 min del cierre cancelar patas y enviar venta limit/market de cierre con su propio client_order_id determinista; bloquear nuevas entradas si quedan < X min.
- **Dependencias:** QIE-AUD-400, QIE-AUD-401
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: introduce una nueva orden mutante; requiere la misma disciplina idempotente.
- **Criterios de aceptación:** Ninguna posición QIE abierta a 16:00 ET en simulación; entradas no llenadas canceladas <= 5 s tras expires_at.
- **Test de regresión:** Test con reloj inyectado: intent expirado -> cancel; 15:50 ET con posición -> flatten idempotente.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F15; grep -rn -i 'flatten\|close_position' qie-paper qie-research

#### QIE-AUD-602 (P1, confirmado) — No existe cierre intradía: la operativa puede quedar overnight (bracket day sin flatten ni time-stop)

- **Archivos/líneas:** `qie-paper/oms.py:230-244; qie-paper/preflight.py:187; qie-paper/execution.py:142-157; qie-research/policy.py:92,156-157`
- **Cambio necesario:** Supervisor de sesión: a T-15 min cancelar entradas no ejecutadas; a T-10 min cerrar posición con orden marketable limit y cancelar piernas; reintentos y kill switch si no queda plano a T-2 min; usar caducidad de broker para la entrada (cancelar al expirar la recomendación).
- **Dependencias:** OMS: estado de cierre; QIE-AUD-601.
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: órdenes de cierre son nuevas órdenes y requieren su propio camino de riesgo (reducción de riesgo permitida).
- **Criterios de aceptación:** En simulación shadow, ninguna posición persiste tras 15:58 ET; entrada no ejecutada cancelada en <= 60 s tras expires_at.
- **Test de regresión:** Test de reloj simulado con posición abierta a 15:49 ET -> se genera intent de cierre y bloqueo de nuevas entradas.
- **Reproducción actual:** grep -rn -i 'flat\|overnight\|close_all' qie-paper/*.py


### C04 — Las liquidaciones nunca llegan al risk ledger y el OMS no tiene fuente de verdad de cantidades: límites diario/semanal/drawdown/hard stop inoperantes

Severidad comité: **P1** · Estado: confirmado · Fase: A · Revisores: E04, E06, coordinador

#### QIE-AUD-601 (P1, confirmado) — El risk ledger nunca recibe liquidaciones: stops diario/semanal/drawdown/hard stop son inoperantes

- **Archivos/líneas:** `qie-paper/risk_ledger.py:118-129,140-185; qie-paper/execution.py:120-139; qie-paper/bracket_reconciliation.py:88-110; qie-paper/recovery.py:18-40`
- **Cambio necesario:** Implementar settlement en la reconciliación bracket/recovery: al detectar pierna FILLED o posición cerrada, calcular (precio_salida-precio_entrada)*qty*FX_salida - costes, registrar con entity_id=recommendation_hash; bloquear nuevas entradas si hay posición cerrada sin liquidar (riesgo desconocido).
- **Dependencias:** FX point-in-time al cierre; QIE-AUD-602.
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo-medio
- **Criterios de aceptación:** Tras simular cierre en stop de -0,92 EUR, state() refleja daily_loss=92; posición cerrada sin settlement => execution_allowed=False.
- **Test de regresión:** Test end-to-end shadow: entry fill -> stop fill -> settlement -> ledger -> preflight bloquea al superar 300.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T03)

#### QIE-AUD-405 (P1, confirmado) — El OMS no tiene una fuente de verdad de cantidades: no importa filled_qty/filled_avg_price del REST, proyecta estados contradictorios y los fills de salida nunca se liquidan en el ledger de riesgo

- **Archivos/líneas:** `qie-paper/oms.py:401-404,410-424,474; qie-paper/execution.py:133-137; qie-paper/risk_ledger.py:118-129`
- **Cambio necesario:** Incluir filled_qty/filled_avg_price en RECONCILE y validar coherencia con la suma de FILL; derivar posición de position_qty/positions REST; al CLOSED calcular P&L realizado (entrada vs pata, en EUR con FX verificado) y llamar record_settlement idempotente por intent.
- **Dependencias:** QIE-AUD-401
- **Esfuerzo:** M · **Riesgo del cambio:** Medio.
- **Criterios de aceptación:** Tras cualquier secuencia de eventos/REST, filled_quantity == broker filled_qty y una salida genera exactamente una liquidación.
- **Test de regresión:** Property test de permutaciones de eventos (orden, duplicados, pérdidas) contra snapshot final.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F06, F06b, F14


### C05 — Límites que solo paran tras rebasarse y riesgo planificado ≠ pérdida máxima (costes, gaps, halts)

Severidad comité: **P1** · Estado: confirmado · Fase: A · Revisores: E06, E04

#### QIE-AUD-603 (P1, confirmado) — Los límites de pérdida son 'stop tras rebasar', no presupuesto restante: se puede superar 3/6/10/20 EUR con stops planificados

- **Archivos/líneas:** `qie-research/sizing.py:188-211; qie-paper/risk_ledger.py:174-181`
- **Cambio necesario:** Añadir a available_risk los presupuestos restantes (diario, semanal, drawdown pause, hard stop) menos riesgo abierto y riesgo de cola (buffer de slippage).
- **Dependencias:** QIE-AUD-601
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Propiedad: para todo estado, pérdida_realizada + riesgo_abierto + riesgo_nuevo <= límite de cada horizonte.
- **Test de regresión:** Test parametrizado sobre sizing con estados frontera (299, 599, 999, 1999).
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T02)

#### QIE-AUD-605 (P1, confirmado) — Riesgo planificado ≠ pérdida máxima: el presupuesto no incluye costes, slippage, gaps ni halts; pérdida posible hasta 50 EUR por posición

- **Archivos/líneas:** `qie-research/sizing.py:226-245; docs/contracts/sizing-v1.md:18-20; qie-paper/oms.py:242-243`
- **Cambio necesario:** Añadir buffer de slippage (p. ej. max(2 ticks, k·spread)) y coste de ida y vuelta al riesgo reservado; excluir sesiones con eventos programados del símbolo; límite de nominal por símbolo derivado del gap histórico (p. ej. percentil 99 de gap intradía/overnight).
- **Dependencias:** Datos de eventos (fuente gratuita), QIE-AUD-602.
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Riesgo reservado incluye costes; backtest de estrés con gaps históricos sin superar 3 EUR/día en p99.
- **Test de regresión:** Test unitario: risk_minor >= (entry-stop+buffer)*qty*FX + costes.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E06_ruin_simulation.py


### C07 — Panel 'solo loopback' publicado por el túnel cloudflared de KOGNIT, sin validación de Host y con 9/10 endpoints sin autenticación

Severidad comité: **P1** · Estado: probable · Fase: A · Revisores: E09, E10, coordinador

#### QIE-AUD-900 (P1, probable) — Panel 'solo loopback' publicado vía túnel cloudflared heredado de KOGNIT, sin validación de Host ni autenticación en /api/*

- **Archivos/líneas:** `qie-paper/start-local.ps1:1-2,31; qie-paper/dashboard.py:93-205,233-239; docs/operations/operator-console.md:96-97`
- **Cambio necesario:** 1) Retirar el origen del túnel de KOGNIT o crear un túnel propio de QIE con Cloudflare Access obligatorio (o no publicar). 2) Validar Host contra {127.0.0.1:port, localhost:port} y devolver 421/403 en otro caso. 3) Exigir token de operador (o cookie de sesión SameSite=Strict) para todo /api/*. 4) Rate limiting y límite de hilos.
- **Dependencias:** Confirmar configuración real de cloudflared en el equipo Windows (fuera del repo)
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo; puede romper accesos remotos que el operador use hoy.
- **Criterios de aceptación:** Petición con Host distinto -> 421; /api/* sin token -> 401; prueba externa contra el hostname público -> 403 de Access.
- **Test de regresión:** Test unitario de handler con Host ajeno y sin token; test de create_server con TrustedHosts.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E09_fault_injection.py  # FI-12

#### QIE-AUD-1002 (P1, probable) — El panel 'local-only' se publica por un túnel cloudflared en el puerto de origen 'previamente usado por KOGNIT'; endpoints de estado sin autenticación

- **Archivos/líneas:** `qie-paper/start-local.ps1:1-2,31; qie-frontend/README.md:13; qie-paper/dashboard.py:2,126-134,238-239`
- **Cambio necesario:** Documentar el túnel en una ADR propia de QIE con hostname dedicado, Cloudflare Access (o equivalente) obligatorio y separación de KOGNIT; o desactivarlo. Añadir verificación de arranque que falle si el panel es accesible sin autenticación. Remitir a E09.
- **Dependencias:** E09 (seguridad), propietario
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** ADR publicada; ninguna dependencia de puertos/servicios de KOGNIT; acceso remoto sin autenticación → 403.
- **Test de regresión:** Test/checklist de despliegue que compruebe la ausencia de endpoints públicos no autenticados.
- **Reproducción actual:** grep -n -i cloudflared qie-paper/start-local.ps1 qie-frontend/README.md


### C08 — La autorización del propietario no autentica a ningún humano (SHA-256 sin clave de una frase pública; owner_authorized=True fijo)

Severidad comité: **P1** · Estado: confirmado · Fase: A · Revisores: E09, E07, coordinador

#### QIE-AUD-901 (P1, confirmado) — La 'autorización del propietario' no autentica a ningún humano: el permiso es SHA-256 sin clave de una frase pública, y el propio CLI la fabrica

- **Archivos/líneas:** `qie-paper/oms.py:149-188; qie-paper/operator_cli.py:173,196,201,360; qie-paper/paper_orchestrator.py:156-158`
- **Cambio necesario:** Permiso = HMAC(clave DPAPI del operador, recommendation_hash||nonce||expires) generado solo por un comando interactivo que pide confirmación tecleada; registrar nonces consumidos en una tabla con UNIQUE en el mismo ledger de reservas (consumo atómico); retirar owner_authorized=True hardcodeado.
- **Dependencias:** QIE-AUD-904 (lock) si el comando interactivo comparte lock
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: toca OMS y tests.
- **Criterios de aceptación:** Un permiso fabricado sin la clave es rechazado; reutilizar un permiso tras recrear oms.sqlite3 es rechazado.
- **Test de regresión:** Tests: permiso sin MAC -> OmsError; nonce reutilizado -> rechazo; panel no muestra owner_authorized sin permiso vigente.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E09_fault_injection.py  # FI-05

#### QIE-AUD-704 (P2, confirmado) — El panel declara owner_authorized=True de forma fija y modo PAPER_AUTHORIZED_BLOCKED sin autorizacion; preflight_ready nunca puede ser True (ningun escritor de PREFLIGHT/STREAM/UNIVERSE)

- **Archivos/líneas:** `qie-paper/operator_cli.py:192-215; qie-paper/runtime.py:110-116; qie-paper/readiness_registry.py:12-21,155-167`
- **Cambio necesario:** Derivar owner_authorized de un artefacto de autorizacion registrado; eliminar del ALLOWED los tipos sin productor o implementar sus productores (preflight GET registrado con TTL corto).
- **Dependencias:** ADR-0004 (E06/E09)
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Sin evidencia, mode=RESEARCH_ONLY; cada gate tiene un test que lo pone a True con evidencia real.
- **Test de regresión:** Test de _flags() sin evidencia y con evidencia completa.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E07_repro.py /home/claude/qie-trading  (R5)


### C09 — Kill switch inutilizable con el panel abierto, lock con carrera, ledger manipulable y reloj adelantado ignoran el kill switch

Severidad comité: **P1** · Estado: confirmado · Fase: A · Revisores: E07, E09, coordinador

#### QIE-AUD-702 (P1, confirmado) — El kill switch del CLI no puede activarse mientras la consola/dashboard esta abierta (mismo lock de proceso) y el dashboard no ofrece otra via

- **Archivos/líneas:** `qie-paper/operator_cli.py:328-339, 389-441; qie-paper/process_lock.py:53-54`
- **Cambio necesario:** Excluir kill-switch del lock global (risk_ledger ya serializa con BEGIN IMMEDIATE) o anadir un endpoint POST local autenticado en el dashboard; el dashboard no deberia tomar el lock de escritura para servir lecturas.
- **Dependencias:** QIE-AUD-703
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Con el dashboard en ejecucion, `kill-switch` activa el ledger en <1 s y el panel lo muestra.
- **Test de regresión:** Test que mantiene ProcessLock del dashboard y ejecuta main(['kill-switch', ...]) con runtime temporal.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E07_repro.py /home/claude/qie-trading  (R2)

#### QIE-AUD-903 (P1, confirmado) — El kill switch no puede activarse mientras el dashboard está en marcha (mismo lock de proceso, autoarranque al iniciar sesión)

- **Archivos/líneas:** `qie-paper/operator_cli.py:328,334-339,389; qie-paper/install-autostart.ps1:6,25-29`
- **Cambio necesario:** Kill switch sin lock de proceso (append atómico BEGIN IMMEDIATE ya serializa) o lock separado para escritores; el dashboard no debe tomar el lock de escritura.
- **Dependencias:** —
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** kill-switch funciona con el dashboard activo.
- **Test de regresión:** Test de integración: lock retenido + kill-switch -> kill_switch=True.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E09_fault_injection.py  # FI-11

#### QIE-AUD-703 (P2, confirmado) — ProcessLock basado en fichero O_EXCL tiene carrera TOCTOU al limpiar un lock obsoleto: dos procesos pueden creerse titulares

- **Archivos/líneas:** `qie-paper/process_lock.py:35-60`
- **Cambio necesario:** Usar msvcrt.locking (Windows) / fcntl.flock (POSIX) sobre un descriptor mantenido abierto; el pid queda solo como diagnostico.
- **Dependencias:** ninguna
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** R3 con retraso artificial -> 0/10 ensayos con dos titulares.
- **Test de regresión:** Test multiproceso R3.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E07_repro.py /home/claude/qie-trading  (R3)


### C14 — Diseño de certificación: conjunción de folds de 63 sesiones sin potencia, alpha 0,0025 inerte, stress de costes duplicado, holdout reutilizable, estabilidad vacía, certificación de JSON editable

Severidad comité: **P1** · Estado: confirmado · Fase: B · Revisores: E01, E03, E07, coordinador

#### QIE-AUD-305 (P1, confirmado) — Gate por conjunción de folds con n≤63: potencia casi nula para ventajas plausibles y la potencia BAJA al añadir datos

- **Archivos/líneas:** `qie-research/certification.py:157-172,204-218,247-253; qie-research/quant_metrics.py:57-62; qie-research/replay_pipeline.py:187-191`
- **Cambio necesario:** Sustituir la conjunción por un test sobre la muestra OOS agregada (t/HAC o bootstrap de bloques) con umbral ajustado (t≥3 o DSR≥0,95), más chequeos de estabilidad 'no negativa significativamente' por fold (p.ej. ningún fold con media < -x), y fijar n por análisis de potencia.
- **Dependencias:** 300,302
- **Esfuerzo:** M · **Riesgo del cambio:** Relajar sin rediseñar aumentaría falsos positivos: acompañar de control negativo en CI.
- **Criterios de aceptación:** Control positivo: ≥80 % de aceptación con +0,2R y n≈600; control negativo ≤ alpha nominal.
- **Test de regresión:** Incorporar E03_positive_control y E03_negative_control como tests lentos.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E03_positive_control.py --seeds 15 --out /tmp/qie-audit-E03/pos.json

#### QIE-AUD-300 (P1, confirmado) — El alpha ajustado 0,0025 es un número declarado: ningún IC, p-valor ni test lo usa

- **Archivos/líneas:** `qie-research/certification.py:189-194; qie-research/bootstrap.py:61,185-187; qie-research/validation.py:162; qie-research/experiment_registry.py:148`
- **Cambio necesario:** Calcular el IC/test unilateral al nivel alpha_ajustado (p.ej. cuantil 0,0025 o p-valor bootstrap), acotar hypothesis_index<=max_hypotheses en registro global por familia de datos, o sustituir por Reality Check/SPA/DSR sobre todas las variantes probadas.
- **Dependencias:** 305, 303
- **Esfuerzo:** M · **Riesgo del cambio:** Hace el gate más estricto aún si se mantiene la conjunción de folds: debe rediseñarse junto con 305.
- **Criterios de aceptación:** Test: con alpha 0,0025 el cuantil usado es 0,0025; registrar hipótesis 21 falla.
- **Test de regresión:** Test unitario que fuerza hypothesis_index=21 -> error; test de que el IC cambia con adjusted_alpha.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E03_negative_control.py --seeds 0:100 --costs zero --out /tmp/qie-audit-E03/neg_zero_640.json

#### QIE-AUD-302 (P1, confirmado) — El 'stress de costes' es el mismo test que el IC (gate duplicado) y solo resta 0,05R; PF y DD se calculan sin estrés

- **Archivos/líneas:** `qie-research/quant_metrics.py:113-118; qie-research/bootstrap.py:174,201`
- **Cambio necesario:** Re-ejecutar replay con CostModel estresado (p.ej. half-spread=mediana spread IEX observada, slippage x3) y gate separado; PF/DD con valores estresados.
- **Dependencias:** E04 (spreads reales)
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Gate de coste usa simulación distinta; test que lo diferencia del IC.
- **Test de regresión:** Test con serie que pasa IC pero falla bajo costes x3.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E03_negative_control.py --seeds 0:100 --costs pipeline --out /tmp/qie-audit-E03/neg_pipeline_640.json

#### QIE-AUD-303 (P1, confirmado) — Holdout 'único' solo por experiment_id; el holdout es posicional y se puede reutilizar entre experimentos/datasets; negative_results_recorded fijado a True

- **Archivos/líneas:** `qie-research/experiment_registry.py:119-126,148; qie-research/validation.py:125-126; qie-research/quant_orchestrator.py:97; qie-research/operator_cli.py:463-466,528-530`
- **Cambio necesario:** Tabla global holdout_periods(fecha_inicio, fecha_fin, universo_hash) con UNIQUE; vetar evaluación si se solapa; exportar hash-chain a almacenamiento externo; derivar negative_results_recorded del registro.
- **Dependencias:** none
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Segundo experimento sobre mismas fechas -> RegistryError.
- **Test de regresión:** Test que crea dos experiment_id con mismas sesiones y espera rechazo.
- **Reproducción actual:** inspección

#### QIE-AUD-102 (P1, confirmado) — La 'estabilidad paramétrica' de ORB y VWAP es vacía: los vecinos solo cambian target_r y el target nunca se alcanza

- **Archivos/líneas:** `qie-research/replay_pipeline.py:256-265`
- **Cambio necesario:** Definir vecinos preregistrados sobre parámetros activos (opening_minutes 10/20 si se generaliza, minimum_relative_volume ±25 %, stop ±20 %, umbrales de régimen ±25 %) y exigir que la serie vecina difiera.
- **Dependencias:** QIE-AUD-100, E03
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Al menos un vecino por familia produce outcomes distintos de la base en datos sintéticos.
- **Test de regresión:** Test que falle si base y vecinos producen series idénticas.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_replay_horizon.py

#### QIE-AUD-709 (P1, confirmado) — quant-evaluate-batch certifica outcomes leidos de un JSON sin re-derivarlos del dataset; el hash de codigo registrado es el del evaluador, no el del generador

- **Archivos/líneas:** `qie-research/operator_cli.py:486-572; qie-research/artifact_io.py:62-72; qie-research/operator_cli.py:474-485`
- **Cambio necesario:** Fusionar generate+evaluate en un comando, o registrar el quant-batch en readiness/experiment_registry al generarlo (con code_hash del generador) y exigir en evaluate que batch_hash este registrado y que el code_hash coincida.
- **Dependencias:** E03 (validacion), E09
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo-medio.
- **Criterios de aceptación:** Un batch modificado a mano es rechazado; el informe de certificacion incluye code_hash de generacion == code_hash de evaluacion.
- **Test de regresión:** Test que altera un outcome y espera rechazo.
- **Reproducción actual:** Editar net_r en un quant-batch, renombrar el fichero con su nuevo SHA-256 y ejecutar quant-evaluate-batch (no ejecutado: requiere runtime con DATASET registrado; razonamiento sobre el codigo).


### C15 — Simulador optimista y costes irreales: fill limit al precio de apertura, coste fijo ~6 bps, señales no ejecutadas desaparecen

Severidad comité: **P1** · Estado: confirmado · Fase: B · Revisores: E01, E02, E03

#### QIE-AUD-306 (P1, confirmado) — Modelo de entrada limit: solo llena en aperturas de barra ≤ límite y AL PRECIO DE APERTURA (mejor que el límite); ignora toques intrabarra

- **Archivos/líneas:** `qie-research/backtest.py:315-326; qie-research/replay_pipeline.py:199-204; qie-research/strategies.py:263-266,314-318,352-355`
- **Cambio necesario:** Fill si low≤límite en cualquier barra elegible (incluida la barra en curso tras la latencia) al precio min(límite, open); opcional probabilidad de cola (queue) <1.
- **Dependencias:** E04
- **Esfuerzo:** M · **Riesgo del cambio:** Reduce resultados simulados (esperado).
- **Criterios de aceptación:** Test a mano: toque intrabarra → fill al límite.
- **Test de regresión:** Añadir casos de E03_intrabar a tests/test_qie_backtest.py.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E03_intrabar.py --out /tmp/qie-audit-E03/intrabar.json

#### QIE-AUD-103 (P1, confirmado) — Modelo de costes fijo (≈6 bps ida y vuelta) independiente del spread medido, del tick de 0,01 USD y del redondeo de tasas por orden con 1 acción

- **Archivos/líneas:** `qie-research/replay_pipeline.py:207; qie-research/backtest.py:280-296`
- **Cambio necesario:** CostModel por símbolo: half_spread = max(medio spread mediano IEX, 0,005 USD/precio); tasa fija mínima por orden (0,01-0,02 USD) mientras la cantidad sea 1; estrés ×2. Rechazar señales con coste estimado > 0,15R.
- **Dependencias:** E04 (spreads IEX), E05
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Coste en R reportado por operación; ninguna señal con coste estimado > umbral preregistrado.
- **Test de regresión:** Test de coste con precio 8,76 / riesgo 0,12 USD que exija ≥0,25R.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_orb_fixture_scan.py

#### QIE-AUD-101 (P1, confirmado) — Las señales no ejecutadas desaparecen: ni outcome ni NO_TRADE, y consumen la sesión (selección adversa no contabilizada)

- **Archivos/líneas:** `qie-research/replay_pipeline.py:181-191,205-215`
- **Cambio necesario:** Registrar todos los candidatos con su resultado de ejecución; reportar fill rate; evaluar la expectativa por señal (incluyendo no-fill como 0R) además de por operación.
- **Dependencias:** E03
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** La suma outcomes + no_fill + no_trade = sesiones-símbolo evaluadas.
- **Test de regresión:** Test: escenario runaway produce un registro NO_FILL.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_replay_horizon.py

#### QIE-AUD-209 (P2, confirmado) — Con 1 accion barata y stop en el punto medio del rango, el coste de ida y vuelta consume 12-24 % de R y el riesgo usado es ~0,15 EUR de 1 EUR

- **Archivos/líneas:** `qie-research/strategies.py:255-262; qie-research/sizing.py:226-237`
- **Cambio necesario:** Modelar costes por accion en centimos (no solo bps) en el backtest; gate de coste RT/R <= 0,1; preferir valores con spread <= 1 tick y ATR5 >= 15-20 ticks.
- **Dependencias:** QIE-AUD-202
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Coste RT medido en sombra / R mediano <= 0,10 en el universo final.
- **Test de regresión:** Test de sizing/costes con precio 9 USD y spread 1 c.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E02_orb_wall_stop_vs_atr.py


### C13 — Universo incompatible con 1 acción entera y 50 EUR por símbolo (SPY/QQQ/AAPL/MSFT/NVDA inoperables) y desconectado del pipeline

Severidad comité: **P1** · Estado: confirmado · Fase: B · Revisores: E01, E02, E06, E07, E10

#### QIE-AUD-106 (P1, confirmado) — Universo incompatible con la restricción de 1 acción y 50 EUR por símbolo, y desconectado del pipeline

- **Archivos/líneas:** `qie-research/universe.py:76-128; qie-research/replay_pipeline.py:161-164,227; qie-research/policy.py:94-103`
- **Cambio necesario:** Añadir max_price_usd derivado del límite por símbolo y FX; conectar universe.select al pipeline por sesión con métricas point-in-time; registrar exclusiones.
- **Dependencias:** E05, E06, E10
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Todos los símbolos del universo operables con 1 acción bajo el límite; universo reconstruible por fecha.
- **Test de regresión:** Test: símbolo de 120 USD excluido por PRICE_MAX.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_orb_fixture_scan.py

#### QIE-AUD-202 (P1, confirmado) — Seleccion de universo incompatible con 1 accion entera y tope de 50 EUR por simbolo: sin precio maximo, ranking por volumen en dolares

- **Archivos/líneas:** `qie-research/universe.py:76-128; qie-research/policy.py:95-110; qie-paper/recommendation.py:209`
- **Cambio necesario:** Anadir max_price_usd derivado del tope por simbolo y FX con margen (p. ej. <=0,9x tope) y un filtro de ATR diario en USD compatible con el riesgo por accion; investigar solo sobre ese universo. Alternativa: activar fraccionadas en paper (requiere cambio de restriccion aprobado).
- **Dependencias:** Decision del propietario sobre acciones enteras vs fracciones
- **Esfuerzo:** S · **Riesgo del cambio:** Reduce el universo; puede dejar pocos simbolos con liquidez alta.
- **Criterios de aceptación:** 100 % de los simbolos del snapshot de universo pasan size_long con fractional_precision=0 y un stop tipico.
- **Test de regresión:** test_qie_universe: activo de 230 USD excluido con razon PRICE_ABOVE_CAP.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E02_legacy_and_universe_rules.py ; python3 docs/audit/multidisciplinary/scripts/E02_orb_wall_stop_vs_atr.py

#### QIE-AUD-1000 (P1, confirmado) — El universo observado (SPY, AAPL, MSFT, NVDA, QQQ) es inoperable con 1 acción entera y exposición por símbolo de 50 EUR: replay e investigación no pueden producir operaciones ni recomendaciones

- **Archivos/líneas:** `qie-paper/recommendation.py:209-210; qie-research/replay_pipeline.py:199-209; qie-research/backtest.py:329-342; qie-paper/research_supervisor.py:16; qie-paper/paper_observation.py:12; qie-paper/chart_history.py:15; qie-frontend/src/BrokerChart.tsx:19; qie-research/universe.py:116-120`
- **Cambio necesario:** Antes de seguir capturando evidencia: (1) añadir a UniversePolicy un precio máximo derivado = floor(symbol_cap_eur / fx_usd_eur) con margen; (2) seleccionar un universo líquido ≤ ~50 USD (acciones y ETF con spread ≤20 bps y volumen ≥20 M USD) y reorientar availability-watch/stream/chart a él; (3) en replay_pipeline, filtrar asequibilidad ANTES de elegir el candidato de la sesión y contabilizar las abstenciones por asequibilidad como NO_TRADE explícito.
- **Dependencias:** Aprobación del propietario si se toca el nocional; E01/E03 para preregistro del universo
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo: cambiar el universo no relaja controles; riesgo de sesgo si se elige el universo mirando resultados (elegirlo con reglas preregistradas y datos previos al holdout).
- **Criterios de aceptación:** Ningún símbolo del universo certificable supera el precio máximo derivado; un test demuestra que replay_pipeline no descarta en silencio candidatos inasequibles; el terminal muestra el motivo estructural.
- **Test de regresión:** Test: universo con precio > umbral → excluido con razón PRICE_ABOVE_WHOLE_SHARE_CAP; replay con candidato temprano inasequible y otro asequible → se elige el asequible o se registra NO_TRADE con razón.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E10_viability.py  # ver A_affordability y A_max_price_usd_symbol_cap_50eur

#### QIE-AUD-710 (P2, confirmado) — Universo de observacion cableado a 5 simbolos en dos modulos; universe.py (seleccion <=25 con evidencia) no esta conectado y el tipo UNIVERSE nunca se registra

- **Archivos/líneas:** `qie-paper/research_supervisor.py:16; qie-paper/paper_observation.py:16; qie-research/universe.py:76; qie-research/operator_cli.py:429-438`
- **Cambio necesario:** Comando 'universe-freeze' que ejecute universe.select y registre UNIVERSE; supervisor/observacion leen ese artefacto.
- **Dependencias:** E05
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Un unico origen de la lista de simbolos.
- **Test de regresión:** Test que cambia el artefacto de universo y verifica supervisor/observacion.
- **Reproducción actual:** grep -n 'SYMBOLS =' qie-paper/*.py


### C12 — No existe cadena en vivo: features/régimen/señal solo en replay; propuesta, universo y catalizadores son JSON manuales sin productor

Severidad comité: **P1** · Estado: confirmado · Fase: B · Revisores: E01, E02, E05, E07, E08

#### QIE-AUD-204 (P1, confirmado) — La cadena paper no tiene generador de senales en vivo: la propuesta es un JSON manual y la recomendacion caduca en 10-15 min

- **Archivos/líneas:** `qie-paper/operator_cli.py:103-170; qie-paper/paper_orchestrator.py:84-131; qie-paper/oms.py:149-162; qie-research/strategies.py:62-77`
- **Cambio necesario:** Construir un 'signal runner' paper: barras IEX del stream -> snapshot point-in-time -> features -> regimen -> estrategia -> Proposal firmada automaticamente, con latencia medida (cierre de barra -> tarjeta) y alerta al operador; el humano solo aprueba.
- **Dependencias:** QIE-AUD-200, 201, 205
- **Esfuerzo:** L · **Riesgo del cambio:** Nuevo componente critico; debe reutilizar exactamente el codigo de investigacion (paridad).
- **Criterios de aceptación:** Latencia p95 cierre-de-barra -> tarjeta <= 20 s en 20 sesiones de sombra; 100 % de propuestas generadas por el runner con hash de senal verificable.
- **Test de regresión:** Test de paridad: misma secuencia de barras en replay y en runner produce la misma StrategySignal (hash).
- **Reproducción actual:** grep -rn "orb_long\|vwap_pullback_long\|mean_reversion_long" qie-paper  (sin resultados)

#### QIE-AUD-700 (P1, confirmado) — La cadena dato->feature->regimen->senal->recomendacion no existe en tiempo real; el paper solo acepta una propuesta JSON escrita a mano y no hay punto de entrada de envio

- **Archivos/líneas:** `qie-paper/operator_cli.py:120-124; qie-paper/paper_orchestrator.py:176-185; qie-paper/performance.py:136-163; qie-research/replay_pipeline.py:154-215`
- **Cambio necesario:** Anadir un unico 'session runner' (modulo de composicion) que, por barra cerrada y disponible, reutilice las mismas funciones puras de features/regime/strategies que replay_pipeline (misma ruta de codigo para backtest y vivo), produzca Proposal firmada con hashes reales, registre RECOMMENDATION/NO_TRADE en performance y deje el envio detras de la autorizacion explicita existente.
- **Dependencias:** QIE-AUD-709, decision de producto sobre paper (E10)
- **Esfuerzo:** L · **Riesgo del cambio:** Medio: un runner nuevo puede introducir divergencias backtest/vivo si no comparte exactamente el codigo de replay.
- **Criterios de aceptación:** Una sesion simulada con barras de fixture produce Proposal identica (hash) a la que produce replay_pipeline para el mismo instante; performance registra una fila por sesion.
- **Test de regresión:** Test de integracion extremo a extremo con stubs de red: barras -> Proposal -> dry_run -> fila en performance; y test de paridad replay/vivo.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E07_structure.py /home/claude/qie-trading /tmp/qie-audit-E07/structure.json

#### QIE-AUD-203 (P1, confirmado) — Sin contexto de catalizador/earnings producido por el sistema: la evidencia de catalizador es un JSON manual y 'NONE' habilita operar sin verificar calendario de resultados

- **Archivos/líneas:** `qie-research/operator_cli.py:429-445; qie-research/replay_pipeline.py:123-125; qie-research/strategies.py:206-217; qie-research/regime.py:207-210,249-254; trader-analyst/SKILL.md ("The next report date is not in SEC data")`
- **Cambio necesario:** Definir contrato catalyst-evidence-v1: fuente, URL/hash del documento, available_at, tipo (EARNINGS_BMO, EARNINGS_AMC_PREV, 8K_202, HALT, NONE_VERIFIED con lista de fuentes consultadas). Generar automaticamente al menos: 8-K item 2.02 en las ultimas 24 h via EDGAR (gratuito), y bloquear el dia y el siguiente a un 8-K 2.02. Mientras no exista, tratar NONE como UNKNOWN para paper.
- **Dependencias:** Politica de datos gratuitos (E04/E05)
- **Esfuerzo:** M · **Riesgo del cambio:** Reduce oportunidades; dependencia de EDGAR (gratuito, con User-Agent).
- **Criterios de aceptación:** Ninguna senal paper sin CatalystEvidence con fuente verificable; NONE sin fuentes -> UNKNOWN.
- **Test de regresión:** test_qie_replay_pipeline: NONE sin fuentes produce NO_TRADE CATALYST_UNKNOWN.
- **Reproducción actual:** grep -rn "CatalystEvidence(" qie-research qie-paper

#### QIE-AUD-501 (P1, confirmado) — Las evidencias de universo y catalizadores (earnings) no tienen fuente en el repositorio: son JSON manuales y todas las estrategias quedan en NO_TRADE sin ellas

- **Archivos/líneas:** `qie-research/operator_cli.py:429-445 (json.load en 430 y 432); qie-research/replay_pipeline.py:15-29,113-118,155-157; qie-research/strategies.py:212-216; qie-research/regime.py:251-254; docs/status/first-paper-readiness.md:14`
- **Cambio necesario:** Implementar un adaptador de catalizadores con dos capas: (a) histórico: 8-K Item 2.02 de EDGAR (submissions JSON con acceptanceDateTime) para etiquetar sesiones con publicación de resultados, available_at = acceptanceDateTime; (b) prospectivo: registro diario congelado (hash) del calendario de anuncios visto ese día. Calcular UniverseMetric a partir del propio dataset congelado con as-of anterior a cada sesión.
- **Dependencias:** Política de User-Agent SEC (identidad del operador); decisión del comité sobre la ventana de exclusión.
- **Esfuerzo:** L · **Riesgo del cambio:** Medio: EDGAR acceptanceDateTime no siempre coincide con la hora del comunicado de prensa (puede publicarse antes en wire).
- **Criterios de aceptación:** El pipeline rechaza CatalystEvidence cuyo source_hash no corresponda a un artefacto almacenado; existe un comando reproducible que genera el JSON desde EDGAR con hashes; un test demuestra que un evento con available_at posterior a decision_at no se usa.
- **Test de regresión:** Fixture EDGAR submissions offline -> CatalystEvidence con available_at = acceptanceDateTime; test de look-ahead.
- **Reproducción actual:** grep -rn 'CatalystEvidence\|UniverseMetric' qie-research qie-paper

#### QIE-AUD-806 (P1, confirmado) — La 'asynchronous qualitative analysis' del ADR-0001 no existe: el catalizador es un tri-estado manual sin productor, sin tipo, y VERIFIED se trata igual que NONE

- **Archivos/líneas:** `docs/adr/0001-qie-architecture-and-scope.md:36; qie-research/regime.py:30-33,158-168,207-210,249-264; qie-research/strategies.py:207-217; qie-research/replay_pipeline.py:23-28,123-125; qie-research/operator_cli.py:431-445; docs/operations/alpaca-paper-runbook.md:41-46; docs/status/first-paper-readiness.md:14`
- **Cambio necesario:** (1) Corregir ADR-0001 o implementar un productor determinista de catalizadores desde EDGAR (submissions/acceptanceDateTime, ítems 8-K 1.03, 2.02, 3.01, 4.02, 5.02...) y halts de Nasdaq Trader, con tipos cerrados. (2) Predeclarar el efecto por estrategia y evaluarlo por ablation en walk-forward, con corrección de multiplicidad. (3) Verificar source_hash contra el artefacto almacenado. (4) Calendario de earnings como blackout si se demuestra necesario.
- **Dependencias:** Datos EDGAR históricos (gratuitos); E01/E03 para el protocolo de ablation.
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: añadir un gate más multiplica comparaciones; debe ir predeclarado.
- **Criterios de aceptación:** CatalystEvidence generado por código reproducible con procedencia verificable; tipos de evento; efecto por estrategia documentado y probado fuera de muestra.
- **Test de regresión:** Tests de que VERIFIED con tipo bloqueante produce NO_TRADE en MEAN_REVERSION y de que source_hash se valida.
- **Reproducción actual:** grep -rn 'CatalystEvidence(' qie-research qie-paper; sed -n 249,264p qie-research/regime.py

#### QIE-AUD-108 (P2, confirmado) — Gate de catalizador inerte e inverificable: NONE y VERIFIED pasan igual, NONE lo aporta un JSON del operador

- **Archivos/líneas:** `qie-research/regime.py:249-254; qie-research/strategies.py:206-217; qie-research/replay_pipeline.py:123-125; qie-research/operator_cli.py:431-445`
- **Cambio necesario:** Bloquear 'NONE' sin source_hash de una fuente real o documentar el gate como manual; para ORB considerar earnings/noticias como señal ('stocks in play').
- **Dependencias:** E05, E08
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Catalizador trazable a fuente.
- **Test de regresión:** Test: NONE sin fuente -> UNKNOWN.
- **Reproducción actual:** n/a


### C16 — Régimen y features mal especificados: el régimen mide volatilidad; features homónimas con fórmulas distintas; RVOL sesgado

Severidad comité: **P1** · Estado: confirmado · Fase: B · Revisores: E01, E02, E08

#### QIE-AUD-104 (P1, confirmado) — El detector de régimen usa umbrales absolutos en bps: bajo un paseo aleatorio produce 15-37 % de 'UPWARD_TREND' y su etiqueta es sobre todo función de la volatilidad

- **Archivos/líneas:** `qie-research/regime.py:82-93,184-206`
- **Cambio necesario:** Mantener el régimen como hipótesis BLOCK/INVESTIGATE; sustituir por medidas escaladas por σ y ejecutar la ablación preregistrada (con y sin filtro) antes de usarlo como gate.
- **Dependencias:** E03
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Ablación out-of-sample documentada; etiquetas con frecuencias estables entre niveles de σ bajo el nulo.
- **Test de regresión:** Test bajo paseo aleatorio que acote la frecuencia de UPWARD_TREND.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_regime_vol.py

#### QIE-AUD-105 (P1, confirmado) — Mismos nombres de feature con definiciones distintas: en ORB 'relative_volume20' es vol(última)/media(3 anteriores), 'distance_sma20' es SMA4 y el régimen calibrado para 20 barras se aplica a 4

- **Archivos/líneas:** `qie-research/features.py:135-144,186-204; qie-research/replay_pipeline.py:113-142`
- **Cambio necesario:** Renombrar (rv_vs_prior3, dist_sma4_bps...), versionar el feature set y definir RV time-of-day (vol acumulado a la hora h / media 14-20 días a la misma hora).
- **Dependencias:** E05 (volumen IEX parcial)
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Ningún nombre de feature con dos definiciones; RV comparada a la misma franja horaria.
- **Test de regresión:** Test que falle si dos feature sets exponen el mismo nombre con distinta fórmula.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_orb_fixture_scan.py

#### QIE-AUD-211 (P2, confirmado) — El 'relative_volume20' del ORB es volumen de la barra / media de las 3 barras previas, y el 'regimen' ORB se decide con 15 minutos de datos

- **Archivos/líneas:** `qie-research/features.py:194-203; qie-research/replay_pipeline.py:113-142; qie-research/regime.py:179-203,256`
- **Cambio necesario:** Renombrar a bar_volume_ratio_3 y anadir rvol_tod_14d (point-in-time, con IEX y, si se puede, con volumen consolidado diario gratuito); regimen con datos diarios (tendencia 20-50 dias, volatilidad diaria).
- **Dependencias:** QIE-AUD-210
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Feature documentado y testeado contra calculo manual; regimen estable a lo largo de la sesion.
- **Test de regresión:** Test: rvol_tod_14d con 14 sesiones sinteticas.
- **Reproducción actual:** python3 docs/audit/multidisciplinary/scripts/E02_orb_wall_stop_vs_atr.py

#### QIE-AUD-807 (P2, confirmado) — Las features de apertura reutilizan nombres y umbrales de 20 barras calculados sobre 4 barras (relative_volume20, realized_vol20_bps, distance_sma20_bps)

- **Archivos/líneas:** `qie-research/features.py:165-205; qie-research/replay_pipeline.py:113-136; qie-research/regime.py:82-93`
- **Cambio necesario:** Nombres propios del set de apertura (or_range_bps, or_rvol_vs_20d_same_slot...) y umbrales separados; RVOL respecto a la misma franja horaria de los 20 días previos.
- **Dependencias:** E01/E03
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: invalida resultados previos que dependan de estas etiquetas.
- **Criterios de aceptación:** Features de apertura con definición y umbral documentados y probados.
- **Test de regresión:** Test de que el set de apertura no usa nombres *20.
- **Reproducción actual:** sed -n 165,205p qie-research/features.py


### C17 — Inviabilidad estadística y económica con 200 EUR y ≤1 operación por sesión (300 operaciones ≈ 2,5-3,3 años; detecta solo ≥0,11R)

Severidad comité: **P1** · Estado: probable · Fase: B · Revisores: E01, E03, E06, E10

#### QIE-AUD-1003 (P1, probable) — Inviabilidad estadística y económica del programa con 200 EUR: ≤1 operación por sesión y estrategia, 300 operaciones solo detectan ventajas ≥~0,11R y el resultado económico máximo plausible es de pocos euros al año

- **Archivos/líneas:** `qie-research/replay_pipeline.py:187-191; qie-paper/recommendation.py:197; qie-paper/performance.py:185-192; docs/status/first-paper-readiness.md:84-86`
- **Cambio necesario:** Reorientar el programa a una pregunta de investigación barata: usar todo el histórico IEX disponible (años) con universo asequible, preregistrar 1-2 hipótesis, calcular potencia y fijar el tamaño muestral objetivo por ventaja mínima relevante (p. ej. 0,10R → ~400-900 operaciones); permitir varias operaciones por sesión si son independientes; no medir el éxito en EUR.
- **Dependencias:** E01, E03
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Documento de potencia aprobado; objetivo de n justificado; el terminal muestra n actual, n objetivo y semiancho del IC.
- **Test de regresión:** Test del cálculo de potencia/IC en quant_metrics.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E10_viability.py

#### QIE-AUD-107 (P1, probable) — Ninguna de las tres estrategias tiene ventaja económica demostrada en la forma implementada; ORB diverge de la evidencia publicada y VWAP/MR carecen de respaldo académico

- **Archivos/líneas:** `qie-research/strategies.py:58-77,220-356`
- **Cambio necesario:** Reducir a una hipótesis principal (ORB long en stocks in play, adaptada) y una de control (intraday momentum de mercado vía ETF barato), con preregistro; VWAP y MR en BLOCK hasta evidencia.
- **Dependencias:** QIE-AUD-100/103/106, E03
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Cada estrategia activa tiene ficha de hipótesis con mecanismo, invalidación y referencia replicada.
- **Test de regresión:** n/a
- **Reproducción actual:** n/a (revisión)

#### QIE-AUD-112 (P2, confirmado) — La entrada del replay omite la barra t+1 completa y solo comprueba la apertura frente al límite

- **Archivos/líneas:** `qie-research/backtest.py:311-321; qie-research/replay_pipeline.py:208`
- **Cambio necesario:** Usar barras de 1 minuto para la ejecución o modelar fill si low ≤ límite en t+1 con prioridad conservadora.
- **Dependencias:** E04
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Entrada en t+1 documentada.
- **Test de regresión:** Test de temporización.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E01_replay_horizon.py


### C10 — Ciclo de orden frágil: carrera cancel/fill, eventos no mapeables tumban el stream, POST ambiguo queda en SUBMITTING, evento venenoso, verificación bracket manual

Severidad comité: **P1** · Estado: confirmado · Fase: C · Revisores: E04, E09

#### QIE-AUD-400 (P1, confirmado) — Un DELETE aceptado (HTTP 204) se registra como cancelación firme: la carrera cancel/fill deja una posición abierta que el OMS cree CANCELED y que recovery ignora

- **Archivos/líneas:** `qie-paper/execution.py:142-157; qie-paper/oms.py:594-596; qie-paper/recovery.py:20-23`
- **Cambio necesario:** Añadir CANCEL_REQUESTED/PENDING_CANCEL; tras 204 hacer polling GET /v2/orders/{id}?nested=true hasta estado terminal; permitir FILLED/PARTIALLY_FILLED desde CANCEL_REQUESTED y desde CANCELED si llega execution_id nuevo (con alerta); recovery debe revisar CANCELED recientes del día.
- **Dependencias:** QIE-AUD-401 (stream fiable)
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo: cambia la matriz de estados; requiere tests de transición.
- **Criterios de aceptación:** Un fill posterior a un DELETE 204 termina en FILLED con la posición y patas registradas; recovery reconcilia CANCELED de la sesión.
- **Test de regresión:** Test: ACK -> cancel 204 -> trade_update fill -> estado FILLED; y GET nested 'filled' tras cancel -> FILLED.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # escenario F12

#### QIE-AUD-401 (P1, confirmado) — Cualquier trade_update no mapeable lanza excepción dentro del bucle WebSocket: tumba la conexión, pierde los eventos del intervalo de reconexión y con 5 fallos detiene el servicio

- **Archivos/líneas:** `qie-paper/trade_updates.py:65-82,116-127; qie-paper/stream_service.py:80-90; qie-paper/stream_runtime.py:97-106,118-131`
- **Cambio necesario:** Separar parse/apply: eventos no reconocidos o ajenos -> log + ignorar; duplicados -> no-op idempotente; regresiones -> ignorar con métrica; tras cada (re)conexión ejecutar reconcile REST de intents activos; resetear contador de fallos tras N minutos sanos; soportar todos los eventos documentados.
- **Dependencias:** QIE-AUD-405, QIE-AUD-410
- **Esfuerzo:** M · **Riesgo del cambio:** Medio: ignorar eventos exige métricas para no ocultar defectos.
- **Criterios de aceptación:** Inyectar evento ajeno + duplicado + done_for_day entre eventos válidos no cierra la conexión y los fills válidos se aplican.
- **Test de regresión:** Test de stream_runtime con FakeSocket como F10 esperando fills procesados=1 y 0 fallos.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F07-F11

#### QIE-AUD-902 (P1, confirmado) — Respuestas ambiguas al POST de orden (5xx, cuerpo no JSON, URLError, IncompleteRead) dejan el intent en SUBMITTING sin marcarlo desconocido y propagan excepciones crudas

- **Archivos/líneas:** `qie-paper/alpaca_client.py:182-198; qie-paper/execution.py:75-89; qie-paper/runtime.py:168-170; qie-paper/recovery.py:18-40`
- **Cambio necesario:** En execute(): para SUBMIT_ORDER, cualquier excepción del sender o status >=500 o cuerpo no parseable -> AmbiguousSubmitError; en submit_once capturar Exception tras mark_submit_started y marcar SUBMISSION_UNKNOWN. Contar SUBMITTING como no resuelto en panel y preflight. En recovery, aislar errores por intent y tratar 404 tras ventana de gracia como NOT_FOUND explícito.
- **Dependencias:** —
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo
- **Criterios de aceptación:** Todos los casos de FI-02 terminan en SUBMISSION_UNKNOWN; panel BLOCKED con SUBMITTING; recovery informa por intent.
- **Test de regresión:** Parametrizar test_qie_paper_execution con las 11 respuestas de FI-02.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E09_fault_injection.py  # FI-02..FI-04

#### QIE-AUD-904 (P2, confirmado) — Un evento de fill incoherente se persiste antes de validarse y deja el OMS ilegible (evento venenoso)

- **Archivos/líneas:** `qie-paper/oms.py:337-365,415-425,689-701; qie-paper/trade_updates.py:115-125`
- **Cambio necesario:** En _append, proyectar el estado con el nuevo evento dentro de la transacción y abortar si _project falla; reconcile+fill en una transacción; cuarentena de eventos rechazados.
- **Dependencias:** —
- **Esfuerzo:** M · **Riesgo del cambio:** Medio
- **Criterios de aceptación:** Un sobre-fill no altera la tabla y list_states sigue funcionando.
- **Test de regresión:** Test con fill qty>orden y duplicado: número de filas sin cambios.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E09_fault_injection.py  # FI-15

#### QIE-AUD-410 (P1, probable) — La verificación de la protección bracket depende de un comando manual ('recover') y de campos opcionales group_id/group_role no documentados para el WebSocket trade_updates ni para paper

- **Archivos/líneas:** `qie-paper/bracket_reconciliation.py:38-58; qie-paper/trade_updates.py:70-82,99-105; qie-paper/execution.py:120-139; qie-paper/operator_cli.py:341-353`
- **Cambio necesario:** Hacer una validación de solo lectura en paper (GET nested de una orden existente) y registrar el resultado como evidencia; invocar reconcile_bracket automáticamente tras ACK y tras fill; fallback por legs[]/type; validar antes de escribir RECONCILE.
- **Dependencias:** QIE-AUD-401
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** Tras un fill de entrada, el estado PROTECTED se alcanza sin intervención en < 5 s en una prueba con fake broker; evidencia guardada del payload paper real.
- **Test de regresión:** Test con payload nested sin group_* usando fallback.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E04_fault_injection.py  # F11, F14b


### C11 — Un minuto IEX sin operaciones se trata como hueco irreparable: el stream muere tras 5 barras

Severidad comité: **P1** · Estado: confirmado · Fase: C · Revisores: E05, E04

#### QIE-AUD-500 (P1, confirmado) — Un minuto sin operaciones en IEX se trata como hueco irreparable: el stream queda DEGRADED y el servicio muere tras 5 barras

- **Archivos/líneas:** `qie-paper/stream_health.py:110-124; qie-research/alpaca_minute.py:48-51; qie-paper/stream_service.py:49-61; qie-paper/stream_runtime.py:111-131; qie-paper/stream_supervisor.py:89-90`
- **Cambio necesario:** En fetch_gap aceptar respuesta histórica completa pero con minutos ausentes, registrar cada minuto ausente como NO_IEX_TRADES con hash de la respuesta y cerrar el hueco como VERIFIED_EMPTY; esperar >=30-60 s tras el minuto (barras recalculadas) antes de consultar; no propagar el error de reparación al bucle del socket (cola de reparación aparte con reintentos acotados).
- **Dependencias:** Ninguna externa; coordinar con E07/E09 (supervisión).
- **Esfuerzo:** M · **Riesgo del cambio:** Bajo-medio: hay que distinguir el vacío legítimo de una respuesta histórica truncada (paginación, 15 min).
- **Criterios de aceptación:** Un día sintético con minutos sin barra no deja huecos OPEN tras la reparación, el servicio no lanza excepción y health es HEALTHY si la latencia es correcta; huecos con respuesta no vacía siguen exigiendo cobertura exacta.
- **Test de regresión:** Test con fake socket: barras en minutos 0,2 y sender histórico vacío -> gap CLOSED como VERIFIED_EMPTY, sin MARKET_FAILURE.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E05_data_checks.py  (checks sparse_minute_repair, sparse_minute_health, stream_service_sparse_gap)


### C18 — Cadena hash de readiness se rompe con escritores concurrentes y bloquea todos los gates

Severidad comité: **P1** · Estado: confirmado · Fase: C · Revisores: E07

#### QIE-AUD-701 (P1, confirmado) — readiness_registry.record lee la cabeza de la cadena fuera de la transaccion: escritores concurrentes rompen la cadena hash de forma permanente y bloquean todos los gates

- **Archivos/líneas:** `qie-paper/readiness_registry.py:78-97`
- **Cambio necesario:** Abrir con isolation_level=None y envolver SELECT cabeza + INSERT en BEGIN IMMEDIATE ... COMMIT; anadir busy_timeout; opcionalmente UNIQUE(previous_hash).
- **Dependencias:** ninguna
- **Esfuerzo:** S · **Riesgo del cambio:** Bajo.
- **Criterios de aceptación:** 4 procesos x 50 escrituras concurrentes -> verify() OK en 20/20 ensayos.
- **Test de regresión:** Test multiproceso equivalente a R1 en tests/.
- **Reproducción actual:** python3 -I docs/audit/multidisciplinary/scripts/E07_repro.py /home/claude/qie-trading  (R1)


## Hallazgos P2/P3 no agrupados

| ID | Sev. | Título | Archivo | Cambio | Aceptación | Esfuerzo |
|---|---|---|---|---|---|---|
| QIE-AUD-1001 | P2 | Investigación y paper usan unidades distintas: replay con riesgo 1 USD / nocional 50 USD y costes en bps sin mínimo por orden; paper con 1 EUR / 50 EUR y comisiones regulatorias redondeadas al céntimo | `qie-research/replay_pipeline.py:202,207-208; qie-research/backtest.py:280-296; qie-paper/r` | Parametrizar replay_pipeline con risk_budget y max_notional en EUR convertidos por ecb_fx point-in-time; añadir fixed_fee_per_order=0,01 USD (o modelo de redondeo) y estrés con 0,02-0,03. | Replay y tarjeta aceptan/rechazan el mismo rango de precios; coste mínimo por orden ≥0,01 USD modelado. | S |
| QIE-AUD-1004 | P2 | Límites de riesgo del panel codificados en duro y duplicados (runtime.py, frontend, HTML legado) en lugar de derivarse de la política; faltan posiciones máximas, sector y uso actual de riesgo abierto/exposición | `qie-paper/runtime.py:148-159; qie-frontend/src/TerminalApp.tsx:930,1021; qie-frontend/src/` | Exponer en /api/status los límites desde DEFAULT_POLICY/risk_ledger y el consumo desde reservations; eliminar literales del frontend. | Un cambio de política se refleja sin tocar el frontend; panel muestra riesgo abierto/exposición actuales. | S |
| QIE-AUD-1005 | P2 | El terminal no explica por qué QIE recomienda, rechaza o bloquea: no hay endpoint de tarjetas/NO_TRADE ni razones por candidato; bloqueos de riesgo se muestran como códigos crudos | `qie-frontend/src/FunctionalViews.tsx:197-309; qie-frontend/src/TerminalApp.tsx:201-208,104` | Añadir /api/decisions (últimas N tarjetas, incluidas NO_TRADE, con reasons y hashes) y /api/performance; mapear códigos a texto con causa y acción. | Cada NO_TRADE visible con razones legibles; cada gate con su evidencia y caducidad. | M |
| QIE-AUD-1006 | P2 | Indicador de integridad estático: 'SHA-256 · Cadena verificada al leer' se muestra aunque el ledger no exista o no se haya verificado | `qie-frontend/src/TerminalApp.tsx:1272-1276; qie-frontend/src/ReadViews.tsx:56; qie-paper/d` | Derivar la métrica de AuditResult.verified y head_hash. | Con audit.sqlite3 ausente la vista muestra 'No verificado'. | S |
| QIE-AUD-1007 | P2 | 'Sesiones paper' y '60 sesiones restantes' se presentan como progreso hacia la revisión aunque cuentan sesiones con cualquier evento (incluido NO_TRADE) y no muestran operaciones completadas | `qie-paper/performance.py:191-192; qie-paper/runtime.py:144-145; qie-frontend/src/Functiona` | Mostrar operaciones completadas, n objetivo y IC; marcar 'programa no iniciado' cuando no hay recomendaciones. | La vista muestra n de operaciones y no solo sesiones. | S |
| QIE-AUD-1009 | P2 | Filtro de universo require_fractionable=True contradice la operativa paper de acción entera y excluye activos válidos | `qie-research/policy.py:103,169; qie-research/universe.py:95` | Hacer el requisito condicional al modo de ejecución (fraccional/entera) con ADR. | Universo de acción entera admite no fraccionables. | S |
| QIE-AUD-1010 | P2 | La UI no distingue resultado simulado (Alpaca Paper) de resultado realizado y no advierte de lo que el simulador ignora (slippage, cola, impacto, tasas regulatorias, mejora de precio) | `qie-frontend/src/PrivatePaper.tsx:144-172; qie-frontend/src/FunctionalViews.tsx:479-486; d` | Renombrar a 'PnL simulado (paper)'; panel fijo de limitaciones del simulador; en la revisión de 60 sesiones aplicar haircut de costes. | Ningún texto llama 'realizado' a un resultado paper. | S |
| QIE-AUD-1011 | P2 | Sobreproducto: 18 vistas, gráfico profesional y estética 'liquid glass' para un sistema con 0 estrategias certificadas y 0 recomendaciones; 6 vistas son contenido estático | `qie-frontend/src/TerminalApp.tsx:135-200; qie-frontend/src/FunctionalViews.tsx:48-67,197-4` | Congelar el frontend (solo correcciones de veracidad: QIE-AUD-1004..1007, 1010) hasta QUANT_GATE_PASS real. | No se añaden vistas hasta que exista evidencia cuantitativa. | S |
| QIE-AUD-109 | P2 | ORB sin ventana horaria ni suelo de riesgo; VWAP/MR no pueden operar antes de 11:15 ET | `qie-research/strategies.py:220-267,287,323; trader-entry/entry.py:71; trader-exit/exit.py:` | Añadir no_entries_after preregistrado y min_risk ≥ 3 ticks o 0,15R de costes. | Sin candidatos fuera de ventana. | S |
| QIE-AUD-110 | P2 | Frecuencia máxima de una operación por estrategia y sesión: el n efectivo de 300 exige varios años de datos | `qie-research/replay_pipeline.py:187-191` | Calcular potencia antes de recolectar datos; desempate por criterio preregistrado (RV o coste en R). | Plan de potencia documentado. | S |
| QIE-AUD-111 | P2 | El sizing del replay usa 1 USD de riesgo y 50 USD de nocional (no EUR) y permite >1 acción, a diferencia del paper v1 | `qie-research/replay_pipeline.py:199-209` | Usar sizing.size_long con política y FX, quantity=1 en v1. | Cantidad del replay == cantidad paper. | S |
| QIE-AUD-113 | P2 | Lógica heredada duplicada y divergente (scanner diario y ORB de trader-entry/exit) fuera del pipeline QIE | `trader-scanner/scan.py:516-539,622-644; trader-entry/entry.py:408-559; trader-exit/exit.py` | Marcar heredados como BLOCK para QIE; trasladar a QIE solo flat_by y riesgo mínimo. | Documentación que declare su estado. | S |
| QIE-AUD-205 | P2 | Las estrategias QIE no tienen ventana horaria de entradas: ORB puede disparar a las 15:55 con caducidad recortada a las 16:00 | `qie-research/strategies.py:170,220-267; qie-paper/recommendation.py:194-211` | Anadir entry_window (p. ej. ORB 09:50-11:30; VWAP/MR 10:30-15:00) en cada Spec y un gate TIME_WINDOW en recommendation. | Ningun CANDIDATE fuera de la ventana; gate visible en la tarjeta. | S |
| QIE-AUD-206 | P2 | Reentradas tras ruptura fallida sin limite en la estrategia; la investigacion opera 1 vez/dia en todo el universo y el paper no tiene ese limite | `qie-research/strategies.py:245-254; qie-research/replay_pipeline.py:181-191` | Mover la regla a la estrategia/politica: max_entries_per_symbol_day=1 y max_trades_per_day explicito, aplicados igual en replay y paper. | Mismo numero de operaciones por sesion en replay y en sombra paper. | S |
| QIE-AUD-207 | P2 | Entrada limit al cierre de la barra de ruptura: no llena en continuacion (seleccion adversa) y la replay salta una barra extra por latencia | `qie-research/backtest.py:311-321; qie-paper/oms.py:213,236-238; qie-research/replay_pipeli` | Definir regla de entrada explicita: (a) buy-stop limit a range_high+1 tick con limite de deslizamiento, o (b) limit con llenado intrabarra (low<=limit) desde la barra siguiente inmediata; registrar fill-rate y slippage en sombra; paridad con el paper. | Tasa de llenado y slippage medidos en 60 sesiones de sombra y usados en el modelo de costes. | M |
| QIE-AUD-208 | P2 | Mean Reversion acepta relaciones beneficio/riesgo < 1 con beneficio de centimos; no hay gate de R:R minimo ni de beneficio minimo frente a costes | `qie-research/strategies.py:338-356; qie-paper/recommendation.py:179-211` | Gate MIN_REWARD_RISK (p. ej. 1,0) y MIN_REWARD_COST_MULTIPLE (p. ej. objetivo-entrada >= 3x coste RT) en strategies y recommendation. | Ningun CANDIDATE con R:R < umbral o beneficio < 3x coste. | S |
| QIE-AUD-210 | P2 | Sin contexto de gap, premarket, niveles del dia previo ni mercado: ORB no conoce el cierre anterior y el indice solo actua como filtro de 15 min | `qie-research/strategies.py:220-267; qie-research/replay_pipeline.py:100-136; qie-research/` | Anadir features diarios point-in-time: gap_pct, gap_atr (gap/ATR diario 14), prev_high/prev_low, rvol del primer tramo vs 14-20 dias a la misma hora; bloquear gaps > X ATR sin catalizador verificado; detectar pausas LULD (barra faltante/estado de trading) como NO_TRADE. | Tarjeta muestra gap, ATR diario y RVOL historico; reglas probadas en walk-forward. | M |
| QIE-AUD-212 | P2 | Cadena heredada trader-entry: 'triggered' no caduca ni se invalida y el setup 'level' declara ruptura en gaps que atravesaron el nivel durante la noche | `trader-entry/entry.py:508-536,567-576` | Si el legado se conserva: anadir valid_until y status 'invalidated' a entry.json, exigir cruce desde abajo para level, rechazar en exit.py planes de otra fecha. Preferible: retirar el legado del flujo operativo de QIE (ver QIE-AUD-213). | entry.json con valid_until; exit.py rechaza fecha distinta. | S |
| QIE-AUD-301 | P2 | 'effective_trades' es un recuento bruto; no hay tamaño muestral efectivo | `qie-research/quant_metrics.py:112-115; qie-research/certification.py:238,243; docs/contrac` | Estimar varianza de largo plazo (Newey-West o block bootstrap) y reportar n_eff = n·σ²/σ²_LR. | Campo renombrado o calculado; test con serie AR(1). | S |
| QIE-AUD-304 | P2 | El 'walk-forward' no entrena ni valida nada: train/validation/purge/embargo no se usan; 325 sesiones iniciales se descartan | `qie-research/quant_orchestrator.py:79-83; qie-research/validation.py:119-154` | Evaluar todo el pre-holdout como OOS (parámetros congelados ex ante) y reservar walk-forward real para cuando exista ajuste. | Sesiones evaluadas = sesiones desarrollo. | S |
| QIE-AUD-307 | P2 | Gap por debajo del stop antes de la entrada → abstención PLAN_INVALID: se eliminan perdedores | `qie-research/backtest.py:327-328` | Registrar como operación con salida inmediata a open (pérdida) o, si la orden real se cancelaría, documentarlo y contarlo como NO_TRADE explícito con contador. | Caso a mano produce STOP con R≤-1. | S |
| QIE-AUD-309 | P2 | Bootstrap de bloques móvil no circular, bloque fijo 5, IC percentil con n 30-63: diagnóstico sin calibrar | `qie-research/bootstrap.py:57-65,175-187` | Stationary bootstrap circular con bloque automático; test de cobertura en CI; eliminar o renombrar probability_mean_positive. | Cobertura empírica 95±1 % en AR(1). | S |
| QIE-AUD-310 | P2 | Estabilidad paramétrica trivial: vecinos solo target ±0,1R (o desviación ±2 bps) y no incluye la variante base | `qie-research/replay_pipeline.py:256-265; qie-research/quant_metrics.py:83-98` | Rejilla preregistrada de ±20-50 % en cada parámetro y PBO/CSCV. | Informe de superficie. | M |
| QIE-AUD-311 | P2 | Selección de muestra por sizing: riesgo 1 USD, nocional 50 USD y acciones enteras descartan valores >50 USD y stops >~1 USD sin contarlos | `qie-research/replay_pipeline.py:199-215; qie-research/backtest.py:329-344` | Separar evaluación de la señal (R sin restricción) de la viabilidad con 200 EUR; contar abstenciones. | Contadores de abstención en PipelineResult. | S |
| QIE-AUD-312 | P2 | Supervivencia del universo y métricas de universo estáticas sin derivación point-in-time | `qie-research/replay_pipeline.py:15-20,161-164; qie-research/operator_cli.py:429-438` | Generar UniverseMetric por sesión desde el dataset congelado. | Métrica por sesión verificada. | M |
| QIE-AUD-313 | P2 | Trader Time Machine (heredado): remuestreo i.i.d. de barras, sin costes, entrada al cierre de la barra señal, veredicto 'leans toward target' | `trader-timemachine/timemachine.py:349-424,451-490,631-662` | Marcar como no-evidencia o retirar del flujo QIE. | — | S |
| QIE-AUD-403 | P2 | Fallos ambiguos tras POST mal clasificados: 5xx, 2xx con cuerpo no JSON y URLError no pasan a SUBMISSION_UNKNOWN | `qie-paper/alpaca_client.py:182-198; qie-paper/execution.py:78-96` | Envolver todo el bloque sender+parse en try y mapear: 2xx no parseable/5xx/408/URLError/OSError/HTTPException -> AmbiguousSubmitError; 429 -> RateLimited (estado NOT_SENT reintentable con el mismo client_order_id). | Cada clase de fallo de transporte produce SUBMISSION_UNKNOWN y nunca excepción no tipada. | S |
| QIE-AUD-406 | P2 | Las reservas BOUND dejan de contar en el límite agregado al expirar la recomendación y no se liberan por fills/cierres | `qie-paper/reservations.py:96-103,188-213; qie-paper/paper_orchestrator.py:129-133` | Estado de reserva ligado al OMS: BOUND hasta CLOSED/CANCELED confirmado; liberar en el mismo flujo que la liquidación. | Una reserva BOUND con intent no terminal cuenta en el agregado aunque haya pasado expires_at. | S |
| QIE-AUD-407 | P2 | Recovery sin aislamiento por intent y sin resolución de 'orden no encontrada'; intents PREPARED huérfanos sin salida | `qie-paper/recovery.py:18-40; qie-paper/execution.py:103-117` | try/except por intent con informe; estados NOT_FOUND (tras ventana) y ABANDONED; listar órdenes del día con prefijo 'qie-' para detectar huérfanas del broker sin intent local. | Un intent con 404 no impide reconciliar los demás; existe un camino documentado para cerrar SUBMISSION_UNKNOWN sin editar la base. | S |
| QIE-AUD-408 | P2 | Mapeo de estados de orden incompleto respecto a Alpaca (pending_cancel, done_for_day, replaced, pending_replace, held...) | `qie-paper/oms.py:520-533` | Completar el mapeo y añadir estado CANCEL_REQUESTED; tratar 'held' (patas inactivas) explícitamente. | Cada estado documentado proyecta sin excepción. | S |
| QIE-AUD-409 | P2 | Sin normalización ni validación de tick size ni de la regla de 0,01 USD del stop frente al precio base | `qie-paper/oms.py:195-202,247-273` | Función quantize_price(precio, lado) en recomendación y validación en validate_intent; recalcular risk_minor con los precios cuantizados. | Ningún payload contiene sub-penny; stop <= entry-0.01. | S |
| QIE-AUD-411 | P2 | PROTECTION_ERROR se detecta pero no desencadena ninguna acción, y produce falsos positivos con entradas canceladas | `qie-paper/oms.py:506-517` | Reacción automática (activate_kill_switch + flatten) y condición de posición abierta en _bracket_status. | Pata rechazada con posición -> kill switch y orden de cierre en < 10 s (fake broker). | M |
| QIE-AUD-412 | P2 | IEX + Alpaca Paper dan una sensación de realismo parcial: señales sobre un ~3-5 % del volumen, fills simulados contra NBBO sin cola, impacto, latencia ni mejora de precio | `qie-paper/alpaca_stream.py:10,43-49; qie-paper/preflight.py:189-190; docs/operations/alpac` | Registrar en cada fill: quote NBBO de Alpaca (si disponible) e IEX al envío y al fill; medir slippage vs decisión; tratar paper como prueba de integración, no de rentabilidad; en investigación modelar fill de limit solo con trade-through (precio < limit). | Informe de 60 sesiones con slippage y fill-rate medidos frente a referencia. | M |
| QIE-AUD-413 | P2 | El preflight no evalúa calidad de ejecución: ni spread/quote, ni distancia del límite al precio actual, ni halts/LULD, ni tick; y exige fractionable sin necesidad | `qie-paper/preflight.py:172-200` | Añadir checks de quote/spread/halt/banda y eliminar el requisito fractionable. | Preflight NOT_READY con spread > 10 % de R o símbolo en pausa LULD. | S |
| QIE-AUD-414 | P2 | La latencia humana de aprobación (permiso hasta 300-900 s) y el límite fijo de decisión no se reconcilian con el mercado | `qie-paper/oms.py:149-163,209-219` | Check de banda de precio en submit_once con quote fresca. | submit_once rechaza si \|precio actual - entrada\| > umbral. | S |
| QIE-AUD-415 | P2 | Legacy trader-broker: etiqueta 'PAPER' por defecto independiente de la cuenta real, sin client_order_id ni reconciliación de 'failed', flatten con ventana sin protección | `trader-broker/ticket.py:45-48,368-371,555-583,600-641; trader-broker/SKILL.md:150-172` | Retirar trader-broker del flujo QIE o añadir client_order_id y verificación de cuenta; documentar que no forma parte de QIE. | Ningún ticket muestra PAPER sin confirmación del endpoint. | S |
| QIE-AUD-502 | P2 | build_dataset no comprueba que la barra estuviera cerrada en el momento de la descarga (retrieved_at): acepta barras incompletas si el dataset se crea más tarde | `qie-research/alpaca_adapter.py:195; qie-research/alpaca_dataset.py:142-145; qie-research/o` | En build_dataset comparar available con page.retrieved_at y exigir además retrieved_at >= event_end + 30 s (recalculo de Alpaca) o end de la petición <= now-15 min. | Una página que contiene una barra no cerrada en retrieved_at se rechaza aunque created_at sea posterior. | S |
| QIE-AUD-503 | P2 | El modelo de disponibilidad mide la primera aparición de la barra, pero el dataset guarda la versión final; el stream no recibe updatedBars | `qie-research/availability_collector.py:60-73; qie-research/availability_probe.py:83-104; q` | Guardar el cuerpo de la respuesta 'present' y volver a pedir la misma barra a los +60 s y +1 día; publicar la tasa de discrepancia; si >0, usar delay >= 35 s y suscribir updatedBars. | Informe de discrepancia first-present vs final por símbolo con >=100 observaciones. | M |
| QIE-AUD-504 | P2 | Tipo EUR/USD del BCE sin límite de antigüedad: rate_at y el dry-run paper aceptan cualquier tasa previa | `qie-research/ecb_fx.py:95-102; qie-paper/operator_cli.py:146-153; qie-paper/research_super` | Añadir max_age (p. ej., 96 h) en rate_at y expires_at al registrar FX; marcar FX STALE en el panel. | rate_at lanza error con una tasa de más de 96 h; readiness FX caduca. | S |
| QIE-AUD-505 | P2 | Las exclusiones de sesión nunca se registran: el pipeline descarta en silencio sesiones incompletas (huecos IEX, halts, benchmark incompleto) | `qie-research/operator_cli.py:162-167; qie-research/replay_pipeline.py:238-248; docs/contra` | Generar SessionExclusion durante la ingesta (con calendario) y persistirlas en el manifiesto; publicar el porcentaje de sesiones excluidas por símbolo y motivo; analizar sensibilidad incluyendo sesiones con huecos cortos. | El manifiesto lista cada sesión excluida con motivo; skipped_session_groups = len(exclusions). | M |
| QIE-AUD-506 | P2 | Universo no point-in-time: símbolos elegidos a mano con conocimiento actual (SPY, AAPL, MSFT, NVDA, QQQ) y flags de activo actuales; sin delistings | `qie-paper/chart_history.py:15; qie-paper/research_supervisor.py:16; qie-research/universe.` | Congelar diariamente (hash) el directorio de símbolos y los assets de Alpaca para construir historial propio; para el pasado, usar universo de ETF amplios + reglas de liquidez calculadas as-of; evaluar estrategias por separado en SPY/QQQ (sin sesgo de selección). | Cada experimento registra cómo y cuándo se eligió el universo; test de sensibilidad con universo alternativo. | M |
| QIE-AUD-507 | P2 | Volumen, VWAP y spread derivados de IEX (~2,5 % del volumen) usados como si fueran consolidados en features, régimen y umbrales de universo | `qie-research/alpaca_adapter.py:91; qie-research/features.py:174-203; qie-research/regime.p` | Usar SIP histórico gratuito (end >= 15 min) para investigación y medir la divergencia IEX vs SIP de cada feature en el mismo periodo; sólo certificar features cuya correlación IEX/SIP supere un umbral preregistrado. | Informe de correlación IEX vs SIP por feature y símbolo. | M |
| QIE-AUD-606 | P2 | build_card y build_intent no recalculan risk_minor/notional_minor desde precios y cantidad | `qie-paper/recommendation.py:175-210; qie-paper/oms.py:195-208` | Pasar FX hash/tasa en la card y recomputar en build_card y build_intent; rechazar discrepancias > 1 cent. | build_card rechaza risk_minor inconsistente. | S |
| QIE-AUD-607 | P2 | Las reservas de riesgo caducan con la recomendación y nunca se liberan/cierran con la posición: el límite agregado de 2 EUR no mide el riesgo abierto | `qie-paper/reservations.py:96-103,188-213; qie-paper/paper_orchestrator.py:129-133` | Estados BOUND->OPEN->SETTLED; la caducidad solo aplica a ACTIVE no vinculada; liberar en settlement. | Reserva BOUND con posición abierta cuenta en el agregado hasta settlement. | S |
| QIE-AUD-608 | P2 | La implementación de reservas usada en paper no es el adaptador aprobado en ADR-0002 | `qie-paper/reservations.py:36-218 vs trader-risk/reservations.py:567-985; docs/adr/0002-res` | Unificar en un adaptador que cumpla el contrato, con eventos append-only. | El camino paper pasa reservation_store_contract. | M |
| QIE-AUD-609 | P2 | FX sin antigüedad máxima, sin bandas de plausibilidad y sin tope absoluto en USD | `qie-research/sizing.py:117-127; qie-research/ecb_fx.py:95-102; qie-paper/paper_orchestrato` | Añadir max_age, banda y tope USD (p. ej. 60 USD/símbolo, 190 USD bruto) en sizing y OMS. | FX fuera de banda o > N días => BLOCK FX_INVALID. | S |
| QIE-AUD-610 | P2 | Kill switch y pérdidas dependen de un fichero en un runtime root configurable; sin anclaje, sin backup y sin procedimiento de reanudación de la pausa | `qie-paper/runtime.py:29-48; qie-paper/operator_cli.py:239-268,322-339; qie-paper/risk_ledg` | Ruta fija + marcador de génesis en el OMS/readiness; preflight exige que el ledger contenga la cabeza esperada (anclada en artefacto de evidencia); procedimiento firmado de reanudación de pausa. | Ledger nuevo con OMS no vacío => BLOCK. | S |
| QIE-AUD-611 | P2 | Autorizaciones auto-declaradas: execution_config(True, True), paper_program_authorized + cualquier hash, frase de permiso generada por código, owner_authorized=True fijo | `qie-paper/config.py:93-100; qie-paper/operator_cli.py:173,196-202,360; qie-paper/recommend` | Registrar en readiness_registry un tipo OWNER_AUTH con artefacto firmado; build_card verifica que paper_authorization_hash coincide; permiso por orden leído de stdin/TTY con desafío aleatorio. | Card con hash de autorización no registrado => NO_TRADE. | S |
| QIE-AUD-612 | P2 | Restricciones aprobadas vs comportamiento: '1 acción' no impuesta, 4 posiciones/80 %/sector inalcanzables o no aplicados, exposiciones fijadas a 0 en CLI, límites duplicados en ≥6 sitios | `qie-paper/oms.py:199-200; qie-paper/preflight.py:195-198; qie-paper/operator_cli.py:155-16` | Importar límites desde policy.py en todos los módulos; decidir y documentar si v1 es exactamente 1 acción (añadir check quantity == 1) o 'acciones enteras'. | grep de literales de límites fuera de policy.py = 0. | S |
| QIE-AUD-613 | P2 | 200 EUR/acción entera/50 EUR/1 EUR: el riesgo de 1 EUR casi nunca liga; R real heterogéneo (0,03-0,99 EUR) y costes de 0,1-2,5 R según estrategia | `qie-research/sizing.py:205-245; qie-research/strategies.py:58-77,255-262,312,349` | Evaluar paper en R; filtrar señales con coste estimado > 0,2 R; medir distribución empírica de stop_bps y spreads IEX por estrategia antes de certificar. | Informe empírico de stop_bps, coste_bps y fracción de señales ejecutables. | S |
| QIE-AUD-614 | P2 | Límites EUR mal escalados respecto a la muestra de certificación: con R=1 EUR el hard stop (20R) se alcanza con alta probabilidad antes de 300 operaciones incluso con expectativa positiva | `qie-research/policy.py:80-85; qie-paper/recommendation.py:197` | Definir pausa/hard stop en R (p. ej. 10R/20R) y en EUR; usar regla secuencial (SPRT/CUSUM sobre R) para abandonar estrategias. | Documento de calibración con P(falsa parada) y P(no detectar E<0). | S |
| QIE-AUD-707 | P2 | Limites de riesgo cableados como literales y repetidos en al menos 6 modulos; sector 50 % y maximo 4 posiciones no se aplican en la ruta paper | `qie-paper/runtime.py:149-159; qie-paper/reservations.py:87-102; qie-paper/oms.py:207; qie-` | Inyectar policy.DEFAULT_POLICY.risk en reservations/oms/recommendation/runtime; calcular exposicion abierta desde reservas activas + OMS en prepare(). | Un unico literal por limite en el repo; test que cambia la politica y verifica que todos los consumidores la respetan. | M |
| QIE-AUD-708 | P2 | Sin atomicidad entre los 5+ ficheros SQLite: una reserva queda BOUND sin intent en el OMS si el proceso cae entre validate_and_bind y register_intent; release() no tiene llamadores | `qie-paper/execution.py:73-76; qie-paper/runtime.py:37-48; qie-paper/reservations.py:188-21` | Consolidar oms/reservations/risk/audit/performance en un unico fichero paper.sqlite3 con transacciones compartidas, o usar ATTACH + una transaccion; anadir paso de recovery para reservas BOUND sin intent. | Fallo inyectado entre bind y register deja estado consistente tras recover. | M |
| QIE-AUD-711 | P2 | Composicion por diccionario 'modules' sin contratos ni paquete: 45 modulos cargados por ruta en cada invocacion, helpers duplicados (_utc en 30 modulos, _hash en 19, DST manual en 9 modulos heredados) | `qie-paper/operator_cli.py:16-42; qie-research/operator_cli.py:18-23,226-241; tests/_load.p` | Renombrar a paquete importable (qie_research/, qie_paper/, qie_common/) manteniendo la inyeccion explicita solo para red/reloj; extraer qie_common.canonical (hash, utc, decimal). | 0 definiciones duplicadas de _utc/_hash fuera de qie_common; mypy pasa en modo basico. | L |
| QIE-AUD-712 | P2 | Replay lento y con memoria lineal alta: ~0,8-1,1 s por simbolo-sesion (20 s/dia, 129 s/5 dias con 25 simbolos), 60-70 % del tiempo en hashing/validacion canonica repetida y revalidacion O(n^2) del contexto; ~2,6 KB RSS por barra | `qie-research/replay_pipeline.py:100-107,154-183,266-281` | Memoizar features por (symbol, event_start) y benchmark por sesion; reutilizar entre variantes. | Mismo run_hash con y sin cache; tiempo reducido >5x. | S |
| QIE-AUD-802 | P2 | news.py no sanea ni delimita texto externo: saltos de línea forjan entradas, enlaces arbitrarios pasan tal cual | `trader-news/news.py:215-219,241-255,449-469` | Normalizar con ' '.join(s.split()), truncar a 300 caracteres, rechazar/anotar enlaces fuera de lista blanca, añadir 'source_trust':'untrusted_third_party' en JSON. | Probe N1 y N2 en PASS. | S |
| QIE-AUD-803 | P2 | Identificación de activos por pertenencia al feed y regex '(TICKER)'/'$TICKER': el 56 % de los titulares del feed TSLA del fixture no tratan de Tesla | `trader-news/news.py:327-351` | Para catalizadores operativos usar fuentes con emisor inequívoco (EDGAR por CIK, halts por símbolo). Para titulares, exigir mención del nombre/alias/ticker en el título y registrar 'match_reason'. | Precisión de atribución ≥0,95 en un set etiquetado de ≥300 ítems del universo QIE. | S |
| QIE-AUD-804 | P2 | Clasificación de eventos por regex sin negación ni sentido, sin evaluación de precisión/recall | `trader-news/news.py:77-88,348-350` | No usar estas etiquetas para decisiones. Si se necesitan, regex sensible a mayúsculas para siglas (Fed, CEO), negación simple y evaluación contra set etiquetado; comparar con Loughran-McDonald y FinBERT local (§8). | Informe de precisión/recall por etiqueta en ≥300 ítems; ninguna etiqueta de titulares se usa en gating sin precisión ≥0,9. | M |
| QIE-AUD-805 | P2 | news.py marca como vistos ítems fuera de la ventana (futuros respecto al reloj o antiguos) y nunca los muestra después | `trader-news/news.py:411-435,525,535` | remember([i for i in items if i in window]) o solo 'shown'; test de regresión. | Probe N5 en PASS. | S |
| QIE-AUD-808 | P2 | trader-analyst no es point-in-time ni mide sorpresa: sirve como lectura humana, no como señal ni para backtest | `trader-analyst/facts.py:141-163,195-210,269-275; trader-analyst/SKILL.md:153-155` | No conectarlo a QIE. Si se necesita blackout de earnings, usar fechas de 8-K ítem 2.02 (acceptanceDateTime) históricas como proxy point-in-time. | Ningún módulo qie-* importa facts.py; si se usa, fixture de point-in-time. | S |
| QIE-AUD-810 | P2 | No hay ningún componente de IA/ML en QIE ni infraestructura para evaluarlo; 'Intelligence' es un conjunto de reglas deterministas | `qie-research/*.py, qie-paper/*.py (grep sin coincidencias); docs/adr/0001-qie-architecture` | Documentar explícitamente que QIE v1 es determinista; diferir cualquier IA a una fase con protocolo de evaluación (§9 del informe). | ADR actualizado; plan de evaluación aprobado antes de cualquier modelo. | S |
| QIE-AUD-906 | P2 | Kill switch ineficaz con reloj adelantado: risk_ledger.state ignora eventos con occurred_at futuro | `qie-paper/risk_ledger.py:140-153 (bucle con 'if event_at > as_of: continue')` | Aplicar KILL_SWITCH_ON por secuencia, no por tiempo; registrar reloj monotónico y comparar con hora del broker (/v2/clock) en preflight. | Kill switch activo aunque occurred_at > as_of. | S |
| QIE-AUD-907 | P2 | Cadenas de hash, filas de reservas, permisos e informes de preflight sin clave ni ancla externa: truncado de cola y reescritura coherente indetectables | `qie-paper/observability.py:94-146; qie-paper/risk_ledger.py:74-115; qie-paper/oms.py:322-3` | HMAC-SHA256 con clave DPAPI por ledger; head firmado exportado periódicamente; preflight firmado y con hashes de respuestas del broker incluidos. | Truncado y reescritura detectados en verify(). | M |
| QIE-AUD-908 | P2 | ProcessLock: TOCTOU al limpiar un lock obsoleto (dos procesos lo adquieren) y release() sin verificar propietario | `qie-paper/process_lock.py:35-60,62-67` | Usar lock del SO sobre un descriptor abierto; release comprobando PID propio. | Carrera de FI-10 -> solo un poseedor. | S |
| QIE-AUD-909 | P2 | El agregado de reservas ignora reservas BOUND caducadas aunque la orden/posición siga viva | `qie-paper/reservations.py:96-103` | Contar BOUND sin filtro de caducidad hasta RELEASED; liberar solo desde reconciliación con estado terminal. | Riesgo reservado nunca >200 con BOUND vivas. | S |
| QIE-AUD-910 | P2 | Sin auditoría operativa real, sin alertas y sin backups de los ledgers de qie-paper | `qie-paper/observability.py:94-127 (sin llamadas en producción); docs/operations/sqlite-res` | Cablear observability.record en execution/recovery/kill switch; alerta local (toast Windows) + correo gratuito; tarea programada de backup con sqlite3 backup API y manifiesto. | Cada transición OMS produce evento de auditoría; backup diario verificado. | M |
| QIE-AUD-911 | P2 | Calidad de pruebas: validadores críticos sustituidos por lambdas True, contrato A02 limitado a módulos heredados, 2 tests rojos en main y sin CI | `tests/test_qie_paper_execution.py:58-66; audit-tests/test_a02_safety_contract.py:23-84; te` | Convertir los escenarios FI-01..FI-15 en tests de regresión; CI gratuito (GitHub Actions) con pytest en Windows y Linux. | CI verde obligatorio; FI-* en la suite. | M |
| QIE-AUD-912 | P2 | Supply chain: dist/ versionado sin build reproducible ni procedencia, sin CI, dependencias Python sin hashes y uvx sin versión | `qie-frontend/dist/*; qie-frontend/package.json; requirements-paper.txt; trader-broker/clau` | Build en CI, hash del bundle en el repo y verificación en el arranque del panel; pip --require-hashes; npm ci. | Hash del bundle reproducible en CI. | S |
| QIE-AUD-1008 | P3 | HTML legado de respaldo con valores por defecto engañosos: capital 20000 por defecto, '\|\|60' muestra 60 restantes cuando quedan 0, riesgo abierto/exposición siempre 0,00 € | `qie-paper/dashboard.py:58-59,104-110` | Eliminar el HTML legado o reescribirlo sin defaults; servir error explícito si falta dist. | Sin literales por defecto en el fallback. | S |
| QIE-AUD-1012 | P3 | Deriva documental operativa: puerto 49153 en operator-console.md frente a 8765 en código; README raíz describe day-trader-skill | `docs/operations/operator-console.md:96; qie-paper/operator_cli.py:259; qie-paper/start-loc` | Corregir la doc y el README raíz. | Docs coherentes. | S |
| QIE-AUD-1013 | P3 | Sin soporte fiscal/operativo para un eventual uso real desde España: no hay exportación de operaciones en EUR ni tratamiento de la regla de los dos meses | `qie-paper/performance.py; qie-research/ecb_fx.py (existe FX BCE pero no hay export fiscal)` | No implementar ahora; registrar como requisito previo a cualquier ADR de live. | Requisito documentado. | M |
| QIE-AUD-114 | P3 | Defectos menores de legibilidad en mean_reversion_long | `qie-research/strategies.py:323-342` | Renombrar a bar_open. | n/a | S |
| QIE-AUD-214 | P3 | Escaner heredado: rupturas ORB sin caducidad, sin RVOL ni catalizador, y en dias fuertes marca a una gran parte del universo (beta, no seleccion) | `trader-scanner/scan.py:622-644,686-737,542-575` | Si se usa, anadir columnas still_above, minutes_since, rvol, gap y ordenar por relevancia; preferible portar a QIE un escaner con features point-in-time. | Hits con antiguedad y estado actual. | S |
| QIE-AUD-215 | P3 | Universo exige 'fractionable' aunque el paper v1 opera acciones enteras | `qie-research/universe.py:95-96; qie-research/policy.py:104` | Hacer require_fractionable dependiente del modo (False con whole shares). | Universo con whole shares no filtra por fractionable. | S |
| QIE-AUD-216 | P3 | Sizing devuelve BELOW_MINIMUM_NOTIONAL cuando lo que bloquea es el riesgo por accion (y puede dimensionar 4 acciones, no 1) | `qie-research/sizing.py:226-237` | Devolver RISK_PER_SHARE_EXCEEDS_LIMIT / SYMBOL_EXPOSURE_TOO_SMALL segun binding; aclarar en docs si v1 es 'acciones enteras' o 'una accion'. | Motivos distintos por caso. | S |
| QIE-AUD-217 | P3 | La tarjeta de recomendacion duplica umbrales como constantes, no tiene TTL maximo ni gate de hora/R:R, y sus tests no cubren timing | `qie-paper/recommendation.py:162-167,194-211; tests/test_qie_recommendation.py:1-72` | Parametrizar desde policy.DEFAULT_POLICY y anadir gates TIME_WINDOW, MAX_TTL, MIN_RR, MIN_STOP_TICKS; tests por cada gate. | Cambiar la politica cambia la tarjeta; cada gate tiene test. | S |
| QIE-AUD-314 | P3 | Batch 'overall PASS' si cualquiera de las 3 estrategias pasa; fixtures de tests usan 80 operaciones/fold (inalcanzable: máx. 63) | `qie-research/operator_cli.py:556-559; tests/test_qie_certification.py:10-21` | Tests con folds de 63 sesiones y familia explícita. | — | S |
| QIE-AUD-416 | P3 | Aplicación de trade_updates no atómica y coste O(n^2) por verificación de cadena en cada append | `qie-paper/trade_updates.py:119-127; qie-paper/oms.py:342-344` | apply_update() transaccional en OMS; verificación incremental del head. | Un fallo en record_fill no deja RECONCILE huérfano. | S |
| QIE-AUD-417 | P3 | Stream de mercado: solo canal 'bars' IEX, sin 'updatedBars' ni barras en minutos sin operaciones IEX, lo que genera huecos y reparaciones constantes en símbolos poco negociados en IEX | `qie-paper/alpaca_stream.py:43-49,83-88; qie-paper/stream_service.py:49-61` | Suscribir updatedBars y tratar ausencia de barra como 'sin operaciones' cuando el REST lo confirme. | Sin falsos huecos en minutos sin trades IEX. | S |
| QIE-AUD-508 | P3 | Fuentes heredadas (Yahoo endpoints no oficiales con User-Agent tipo navegador, Stooq, Nasdaq Trader, House Clerk, SEC) fuera del ámbito QIE y con términos incompatibles en el caso de Yahoo | `trader-news/news.py:55-61,180; trader-scanner/scan.py:82-85; trader-entry/entry.py:64; tra` | Aislar trader-* del arranque QIE y documentar que no son fuente de decisión; eliminar Yahoo o limitarlo a uso manual personal. | Ningún flujo QIE ni documentación QIE referencia Yahoo/Stooq. | S |
| QIE-AUD-509 | P3 | Reproducibilidad incompleta del manifiesto: no se fija 'asof' de Alpaca ni se registra plan/versión de términos; license_label es texto libre | `qie-research/alpaca_adapter.py:104-116; qie-research/alpaca_dataset.py:113,182-194; qie-re` | Añadir asof=fecha de corte explícita al URL canónico y plan/feed/terms_version al manifiesto. | El URL canónico incluye asof; el manifiesto incluye plan. | S |
| QIE-AUD-510 | P3 | Detección de huecos limitada: no detecta pérdida de barras al inicio de la sesión ni al final (sólo entre dos barras recibidas) | `qie-paper/stream_health.py:110-124,252-260` | Inicializar la referencia con session_open-1 del calendario y cerrar con session_close. | Sesión sintética sin barra de 9:30 genera hueco. | S |
| QIE-AUD-511 | P3 | Regla DST de EE. UU. codificada a mano en tres módulos en lugar de zoneinfo | `qie-research/alpaca_calendar.py:28-36; qie-research/market_clock.py:94-104; trader-news/ne` | Unificar en market_clock y validar contra zoneinfo en tests. | Una sola implementación con test cruzado. | S |
| QIE-AUD-512 | P3 | Caché de CIK de la SEC sin caducidad y validación débil del User-Agent en trader-news | `trader-news/news.py:148-155,198-206` | TTL de 24 h. | Mapa refrescado. | S |
| QIE-AUD-615 | P3 | Gateway de referencia: TTL 900 s, acepta SHORT, sin límites; ReservationBook confía en el texto del veredicto | `trader-risk/gateway.py:134,179-186; trader-risk/reservations.py:386-387,427-432` | TTL ≤ 5-10 s para entrada, BLOCK para SHORT, verificar GatewayDecision por hash. | Tests adversariales. | S |
| QIE-AUD-616 | P3 | Día de riesgo en UTC y check.py fail-open sin marcas de tiempo | `qie-paper/risk_ledger.py:158-162; trader-risk/check.py:425-426` | Usar fecha de sesión del calendario verificado; price_times obligatorio. | Tests de borde. | S |
| QIE-AUD-617 | P3 | Universo exige 'fractionable' aunque paper v1 usa acciones enteras | `qie-research/policy.py:105,168-170; qie-paper/preflight.py:184-185` | Eliminar el requisito en paper v1 (con aprobación). | — | S |
| QIE-AUD-713 | P3 | Hilos daemon sin supervision: excepciones no previstas (OSError en _write, errores en heartbeat) terminan hilos en silencio y el estado publicado queda congelado como 'fresco' hasta 150 s; FX traga cualquier excepcion | `qie-paper/research_supervisor.py:31-60,282-343,352-359,406-412; qie-paper/operator_cli.py:` | Envolver el cuerpo de cada hilo en un bucle supervisado que registre la clase de excepcion en audit.sqlite3 y exponga liveness en el panel. | Un fallo inyectado aparece en el panel como hilo caido en <60 s. | S |
| QIE-AUD-714 | P3 | Clase RuntimeError en runtime.py sombrea el builtin (y hereda de ValueError) | `qie-paper/runtime.py:10-11` | Renombrar a RuntimeLedgerError manteniendo alias temporal. | ruff A001 limpio. | S |
| QIE-AUD-715 | P3 | Las lecturas del panel/'status' abren conexiones de escritura (creacion de esquemas, PRAGMA WAL) y el dashboard retiene el lock global durante toda su vida | `qie-paper/operator_cli.py:322-376,389; qie-paper/research_supervisor.py:84-85,137-138,176-` | Usar open_read_runtime para status/dashboard y mode=ro en research_supervisor; tomar el lock solo para comandos que escriben. | status funciona con el runtime en un directorio de solo lectura. | S |
| QIE-AUD-809 | P3 | trader-pelosi no tiene encaje ni valor demostrable para QIE (intradía, long-only, flat al cierre); además el aviso 'LATE' ignora la regla de 30 días desde la notificación | `trader-pelosi/ptr.py:59,194-196,244-247; trader-pelosi/SKILL.md:24-27,154-158` | REMOVE del alcance QIE (archivar). Si se conserva, late = filed > min(notified+30, date+45). | No forma parte del flujo QIE. | S |
| QIE-AUD-811 | P3 | Salidas mediadas por LLM no son reproducibles ni auditables (sin versión de modelo, prompt, entrada ni registro) | `trader-news/SKILL.md:69-74; trader-analyst/SKILL.md:189-192; trader-timemachine/SKILL.md:3` | Si se mantiene algún resumen LLM: fuera del camino crítico, guardar entrada (hash), modelo, prompt versionado y salida en el event store; nunca como insumo de decisiones. | Ningún texto LLM influye en el flujo sin registro. | S |
| QIE-AUD-913 | P3 | secret_store: payload descifrado no dict produce TypeError no controlado; no se valida prefijo de clave paper; secretos en str inmutables | `qie-paper/secret_store.py:113-128; qie-paper/config.py:36-54` | isinstance(payload, dict) antes de set(); advertencia si key_id no empieza por 'PK'. | Payload no dict -> SecretStoreError. | S |
| QIE-AUD-914 | P3 | Scripts PowerShell: stop-local mata cualquier proceso 'python' del puerto; start-local reasigna la variable automática $args; autoarranque sin health check | `qie-paper/stop-local.ps1:8-12; qie-paper/start-local.ps1:15-16; qie-paper/install-autostar` | Guardar PID en fichero y verificar línea de comandos; renombrar $args a $cliArgs. | stop-local solo detiene el PID propio. | S |
