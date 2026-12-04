# Resumen E06 — Chief Risk Officer (Gestión de riesgos)

**Veredicto**: los controles están bien diseñados y son correctos como piezas aisladas (144 tests en verde), pero la cadena que conduce a la OMS no es la que exigen el contrato y los ADR. El Risk Gateway no se invoca, el ledger de pérdidas nunca recibe datos y no hay cierre intradía. La exposición actual es nula, porque ningún comando del CLI llama a submit_once/execute y el preflight exige 0 posiciones y 0 órdenes. Promoción a paper: **BLOQUEADA** hasta cerrar QIE-AUD-600, 601 y 602. Nota de "Gestión de riesgos": **3/10** (cobertura 90 %).

## 5 hallazgos principales
1. QIE-AUD-600 (P0): paper_orchestrator.prepare() fija "PASS_RESEARCH" (línea 123). gateway.evaluate solo se usa en tests. Con kill switch y cotización de 20 min sale igualmente una card READY (T01).
2. QIE-AUD-601 (P1): record_settlement no tiene llamadores productivos, así que los stops de 3/6/10/20 EUR nunca se activan (T03).
3. QIE-AUD-602 (P1): entrada limit-day viva hasta el cierre, sin flatten ni time-stop. La posición puede quedar overnight.
4. QIE-AUD-603 (P1): los límites actúan "tras rebasar". Pérdida posible con stops planificados: 3,91 EUR/día, 6,91 EUR/semana y 20,91 EUR frente al hard stop (T02).
5. QIE-AUD-604 (P1): el camino heredado trader-budget/check.py/trader-broker + alpaca-mcp opera con 50 USD/operación, 150 USD/día y 75 % por posición, y en live solo emite una advertencia (T13).
Además: QIE-AUD-605 (P1), el riesgo planificado no es la pérdida máxima (stop-market, gaps; hasta 50 EUR por posición). P2: 606-614. P3: 615-617.

## Discrepancias de restricciones
- Pérdida diaria, semanal, pausa y hard stop: NO funcionan (sin datos, y rebasables). Sin overnight: NO implementado. 1 acción entera: NO se impone (la cantidad entera puede llegar a 11).
- 4 posiciones / 80 % / sector 50 %: inalcanzables, porque el preflight impone una sola posición (más estricto). El CLI pasa las exposiciones como 0.
- 1 EUR/operación y 2 EUR abiertos: parciales (sin costes ni gaps; las reservas caducan). EUR/USD: procedencia OK, pero sin edad máxima ni bandas. Live: prohibido en QIE, pero posible por el camino heredado.

## Respuestas clave
- Gateway: determinista sí; fail-closed en su alcance (con TTL 900 s y acepta SHORT); obligatorio NO.
- Concurrencia de reservas: correcta (T05, T15). TOCTOU residual ≤10 s, aceptable.
- Universo: precio entre 5 USD y ≈53-59 USD (según tipo FX 0,95-0,85). Quedan fuera SPY/QQQ/IWM/DIA (no verificado hoy con fuente). Sin datos observables no se da recuento de instrumentos (criterio A7: medir con IEX).
- El límite de 1 EUR casi nunca liga: el que liga es 50 EUR/símbolo, y el R real queda en 3-50 céntimos. El coste en R es C_bps/stop_bps y no depende del capital. VWAP y reversión: 0,25-1,25 R por operación con costes de 10 pb (escenario, sin medir).
- Ruina: con R=1 EUR, E=0 y N=300, P(DD≥20 EUR)=0,72; con E=+0,1R sigue siendo 0,36. Con R=0,25 EUR y E=−0,1R baja a 0,03. Hay que definir los límites en R y añadir CUSUM/SPRT.
- Muestra: ≈390 operaciones para detectar E=+0,1R, es decir ≈1,5-3 años con una posición a la vez.
- Fuentes externas no accesibles en esta sesión (WebFetch bloqueado). Ningún hallazgo depende de ellas.
