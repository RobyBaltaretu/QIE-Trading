# QIE — trabajo abierto y decisiones de proveedores (2026-12-04)

Estado observado a las 09:38 UTC: `RESEARCH_ONLY/BLOCKED`, credenciales paper presentes, OMS con cero intents. Dataset, autorización owner, estrategia, stream y preflight no pasan. Disponibilidad: cero observaciones de las 100 y cinco sesiones exigidas **por símbolo**. Stream fuera de sesión: cero gaps del día UTC y siete intervalos IEX históricos sin resolver. El panel local sigue en modo research. Este documento registra backlog y propuestas; no habilita paper, live, suscripciones ni nuevos proveedores.

## Tareas abiertas en Central Brain

Hay **34 tareas abiertas** de 36; QIE-001 y QIE-002 están DONE. Prioridad y dependencias proceden de cada registro de tarea. `IN_PROGRESS` significa trabajo iniciado, no gate aprobado. QIE-029 permanece fuera de alcance por la decisión de no integrar KOGNIT/Ballenas; QIE-031 sigue NO-GO live.

| Tarea | Prioridad | Estado | Dependencias | Trabajo |
| --- | --- | --- | --- | --- |
| QIE-003 | P0 | IN_PROGRESS | QIE-002 | ADR arquitectura y alcance |
| QIE-004 | P0 | IN_PROGRESS | QIE-003 | Evaluar proveedores y presupuesto |
| QIE-005 | P0 | IN_PROGRESS | QIE-004 | Ingesta histórica point-in-time |
| QIE-006 | P0 | IN_PROGRESS | QIE-004 | Streaming y calendario |
| QIE-007 | P0 | IN_PROGRESS | QIE-003 | Event store y contratos |
| QIE-008 | P0 | IN_PROGRESS | QIE-005,QIE-006,QIE-007 | Feature Engine |
| QIE-009 | P0 | IN_PROGRESS | QIE-005,QIE-007 | Motor backtest y costes |
| QIE-010 | P0 | IN_PROGRESS | QIE-008,QIE-009 | ORB avanzado |
| QIE-011 | P0 | IN_PROGRESS | QIE-008,QIE-009 | VWAP Pullback |
| QIE-012 | P0 | IN_PROGRESS | QIE-008,QIE-009 | Mean Reversion |
| QIE-013 | P0 | IN_PROGRESS | QIE-008 | Detector de régimen |
| QIE-014 | P0 | IN_PROGRESS | QIE-009 | Time Machine v2 |
| QIE-015 | P0 | IN_PROGRESS | QIE-009 | Protocolo walk-forward |
| QIE-016 | P0 | IN_PROGRESS | QIE-010,QIE-011,QIE-012,QIE-013,QIE-014,QIE-015 | Certificar o rechazar estrategias MVP |
| QIE-017 | P0 | IN_PROGRESS | QIE-007,QIE-008 | Sizing y riesgo de cartera |
| QIE-018 | P0 | IN_PROGRESS | QIE-017 | Risk Gateway y abstención |
| QIE-019 | P0 | IN_PROGRESS | QIE-016,QIE-018 | Recommendation API y ficha |
| QIE-020 | P1 | TODO | QIE-005,QIE-007 | SEC/news/macro point-in-time |
| QIE-021 | P1 | TODO | QIE-020 | Analista IA asíncrono |
| QIE-022 | P1 | TODO | QIE-016,QIE-019 | Scoring y ranking |
| QIE-023 | P1 | TODO | QIE-016,QIE-022 | Meta-labeling y registro ML |
| QIE-024 | P1 | IN_PROGRESS | QIE-018 | OMS paper y reconciliación |
| QIE-025 | P1 | IN_PROGRESS | QIE-006,QIE-007,QIE-019 | Observabilidad y alertas |
| QIE-026 | P1 | IN_PROGRESS | QIE-019,QIE-025 | Learning/performance |
| QIE-027 | P1 | IN_PROGRESS | QIE-019,QIE-024,QIE-025,QIE-026 | Paper trading y certificación |
| QIE-028 | P2 | TODO | QIE-016 | Estrategias adicionales |
| QIE-029 | P2 | BLOCKED | QIE-003,QIE-019 | Compatibilidad KOGNIT/Ballenas |
| QIE-030 | P3 | TODO | QIE-020 | Congreso/Pelosi |
| QIE-031 | P2 | BLOCKED | QIE-027 | Revisión live independiente |
| QIE-032 | P1 | IN_PROGRESS | QIE-007,QIE-025 | Subtarea QIE-025: regresión adversarial y portabilidad CLI |
| QIE-033 | P0 | IN_PROGRESS | QIE-004, QIE-005, QIE-006, QIE-008, QIE-010, QIE-011, QIE-012, QIE-013, QIE-015 | Comparador retrospectivo IEX/SIP preparado; muestra multisesión y señales pendientes |
| QIE-034 | P0 | IN_PROGRESS | QIE-006, QIE-033 | Semántica verificable de minutos sin barra IEX; clasificación GET sin relajar gate |
| QIE-035 | P0 | IN_PROGRESS | QIE-004, QIE-005, QIE-009 | Captura GET IEX de bid/ask/spread con acceso privado; falta muestra multisesión y coste validado |
| QIE-036 | P0 | TODO | QIE-004, QIE-025 | Entitlements, licencias y exposición remota de market data |

QIE-033 a QIE-036 son las cuatro carencias añadidas en esta revisión: comparación multisesión IEX/SIP y desacuerdo de señales; ausencia IEX frente a pérdida de transporte; quotes/spread/coste; y entitlement/licencia del panel remoto. Sus criterios de aceptación completos están en las tareas individuales de Central Brain. Las tareas existentes QIE-004/005/006/009/016/017/020/025/027 se enriquecieron con el nuevo diagnóstico; no se duplicaron.

Avance incremental del 4 de diciembre: [captura y diagnóstico observados](../research/iex-quotes-and-gap-diagnostics-2026-12-04.md). QIE-034 y QIE-035 pasan a trabajo en curso; las clasificaciones y las quotes cerradas no certifican datos para operar. El endpoint de quotes exige código local de operador mientras se aclaran derechos de visualización.

Segundo avance: [14 barras IEX recuperadas parcialmente; siete minutos siguen abiertos](../research/iex-gap-partial-recovery-2026-12-04.md). [Comparador retrospectivo](../contracts/feed-comparison-v1.md) implementado sin habilitar SIP en dataset, panel ni live. El análisis de quotes de sesión regular sigue en cero muestras elegibles antes de la apertura.

## Decisiones abiertas

| ADR | Estado | Decisión pendiente |
| --- | --- | --- |
| ADR-012 — Capital paper EUR 1.000 y concentración EUR 750 | PROPOSED en Brain; retirada localmente | No aprobar: la instrucción escrita posterior restaura EUR 200 y los límites de ADR-0003/0004. |
| ADR-013 — Feed primario live US | PROPOSED | IEX condicionado a gates o suspensión de paper hasta feed consolidado. |
| ADR-014 — SIP histórico retrasado | PROPOSED | Referencia retrospectiva con available_at; nunca como IEX live. |
| ADR-015 — Histórico independiente | PROPOSED | Massive Basic opcional tras entitlement/licencia; día anterior. |
| ADR-016 — Quotes y costes | PROPOSED | Quote IEX conservadora o exigir NBBO; coste debe ser verificable. |
| ADR-017 — SEC, noticias y macro | PROPOSED | Fuentes oficiales first-seen; noticias comerciales solo tras derecho verificado. |
| ADR-018 — FX EUR/USD | PROPOSED | BCE informativo con buffer/TTL o fuente transaccional alternativa. |
| ADR-019 — Display y redistribución | PROPOSED | Panel privado para owner; sin terceros sin licencia escrita. |
| ADR-020 — Minutos sin IEX | PROPOSED | No relajar gate hasta probar ausencia legítima separada de transporte. |

ADR-010, ADR-011 y ADR-012 continúan formalmente `PROPOSED` en Central Brain, pero sus alternativas de capital quedan superadas por la instrucción escrita posterior de EUR 200. No deben aprobarse como política concurrente. ADR-002 aprobó presupuesto mensual EUR 0 y ADR-004 seleccionó Alpaca como broker paper; ninguna propuesta anterior altera esas decisiones automáticamente.

## Secuencia de cierre

1. **Datos operativos (P0):** observar la sesión regular del 4 de diciembre de 2026; medir disponibilidad v2 por símbolo, stream, ausencia IEX y quotes, con `event_at`, `available_at`, feed y hash. QIE-004/005/006/033/034/035/036 y ADR-013/014/016/019/020.
2. **Dataset y estrategia (P0):** completar las 100 observaciones en cinco sesiones por símbolo, contrastar IEX/SIP sin lookahead, modelar costes conservadores y ejecutar walk-forward/holdout/vecinos; emitir PASS o REJECT por estrategia. QIE-005/008/009/010–016.
3. **Paper condicionado (P1):** completar los checkpoints 1–4, el preflight y el stream sano con la política de EUR 200, y solo entonces iniciar paper supervisado con permiso por orden. Las 60 sesiones validan ejecución, no rentabilidad. QIE-017/018/019/024–027. La revisión live QIE-031 permanece bloqueada.
4. **Inteligencia adicional (P1–P3):** SEC/news/macro, IA, ranking, ML, estrategias adicionales y Congreso/Pelosi solo tras datos point-in-time y mejora incremental OOS. QIE-020–023/028/030. La integración QIE-029 continúa fuera de alcance.

## Evidencia y límites de proveedor

- [Alpaca Market Data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq): Basic IEX live es una sola bolsa; SIP histórico sin suscripción exige `end` de al menos 15 minutos. QIE observó [siete intervalos IEX ausentes con SIP histórico disponible](../research/iex-gap-recovery-2026-12-03.md). No se rellenan barras IEX con SIP.
- [Alpaca Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading) indica que una cuenta **Paper Only** tiene derecho a usar IEX. El HTTP 200 recibido para SIP histórico no prueba por sí solo el derecho de uso de esta cuenta: QIE-004/036 y ADR-014/019 deben confirmar tipo de cuenta y términos antes de incorporar SIP al dataset certificado o mostrarlo en el panel.
- [Massive Basic](https://massive.com/pricing?product=stocks) y su [regla de disponibilidad](https://massive.com/knowledge-base/article/on-the-free-basic-plan-when-can-i-pull-the-previous-trading-days-data): posible contraste independiente gratuito del día anterior, no señales del día actual. Entitlement y licencia efectivos pendientes.
- [SEC EDGAR API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) y [fair access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data): datos públicos, pero el timestamp de aceptación no equivale por sí mismo a primera disponibilidad observada.
- [BCE](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.es.html): referencia informativa diaria alrededor de las 16:00 CET, no precio de transacción.
- [Alpaca sobre redistribución](https://alpaca.markets/support/redistribute-alpaca-api): su API data no puede redistribuirse libremente. El uso del panel remoto debe seguir siendo privado hasta verificar derechos.

Toda decisión ADR-013–020 permanece propuesta y requiere el flujo de aprobación formal de Central Brain. Ninguna estrategia es rentable por esta evidencia.
