# 08 — Gestión de riesgos (EXPERTO 06, Chief Risk Officer)

- Baseline: `main` @ `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7` (clon local `/home/claude/qie-trading`).
- Rango de hallazgos: QIE-AUD-600 a QIE-AUD-617. Fragmentos: `_work/*-E06.json`, `_work/summary-E06.md`.
- Scripts reproducibles: `scripts/E06_risk_bypass_stress.py`, `scripts/E06_ruin_simulation.py`, `scripts/E06_universe_eligibility.py` (salidas JSON en `/tmp/qie-audit-E06/`).
- No se han enviado órdenes, no se han usado credenciales ni red hacia Alpaca, no se ha modificado código ni límites.

## 0. Veredicto

**La gestión de riesgos de QIE está bien diseñada sobre el papel y es mecánicamente correcta en sus piezas aisladas, pero la cadena de riesgo que realmente conduce a la OMS no es la que describen el contrato y los ADR.** Tres huecos impiden calificarla de obligatoria y fail-closed:

1. **El Risk Gateway no participa** en el camino recomendación → reserva → OMS: `paper_orchestrator.prepare()` escribe el literal `"PASS_RESEARCH"` (QIE-AUD-600, P0). `trader-risk/gateway.py` solo lo importan los tests.
2. **El risk ledger nunca recibe pérdidas** (no hay productor de `record_settlement`): los stops de 3/6/10/20 EUR son decorativos (QIE-AUD-601, P1).
3. **No hay cierre intradía**: la entrada limit-day sigue viva hasta el cierre y nada aplana la posición; la operativa puede quedar overnight (QIE-AUD-602, P1).

A esto se suman límites modelados como "parar tras rebasar" (QIE-AUD-603), un camino heredado capaz de operar —incluso en live— con límites en USD diez a cincuenta veces mayores (QIE-AUD-604) y un presupuesto de riesgo que ignora costes, slippage y gaps (QIE-AUD-605).

Atenuante decisivo para el riesgo **actual**: ningún comando del CLI llama a `execution.submit_once()`/`paper_orchestrator.execute()`; el único camino de red mutante cableado es `cancel-unfilled` (reductor de riesgo). Además el preflight exige **cero órdenes abiertas y cero posiciones** en el broker, lo que limita de facto a una posición de ≤50 EUR. Hoy la exposición posible desde QIE es nula; el P0 bloquea la **promoción** a paper, no describe un incidente.

Controles que **sí** funcionan (hipótesis de fallo refutadas): atomicidad de reservas bajo concurrencia en ambos almacenes (T05, T15), allowlist estricta de endpoint paper y `live_trading_forbidden` (config.py:66-89), long-only en sizing/card/OMS, bracket limit day sin horario extendido (oms.py:230-244), preflight fail-closed ante posiciones, órdenes abiertas, envíos desconocidos, datos obsoletos y kill switch (preflight.py:172-200), OMS idempotente con dedupe de ejecuciones.

Puntuación "Gestión de riesgos": **3/10** (ver `_work/score-E06.json`).

## 1. Alcance y método

Lectura íntegra línea a línea de la partición primaria (ver `_work/coverage-E06.json`): `trader-risk/{gateway,check,reservations}.py` + SKILL.md; `qie-paper/{reservations,risk_ledger,snapshots,readiness,readiness_registry,config}.py`; `qie-research/sizing.py`; `trader-budget/size.py` + SKILL.md (cabecera) + ejemplos JSON; contratos `risk-gateway-v1`, `sizing-v1`, `paper-reservation-snapshots-readiness-v1`; ADR-0002, ADR-0004 (y ADR-0003 como fuente de los límites); `docs/operations/sqlite-reservation-recovery.md`. Secundaria leída completa: `qie-research/policy.py`, `qie-paper/{recommendation,execution,oms,paper_orchestrator,operator_cli,preflight,broker_preflight,recovery,runtime}.py`; parcial: `trader-broker/SKILL.md`, `qie-research/strategies.py` (geometría de stops), `qie-research/ecb_fx.py:95-102`.

Método: (a) tabla documento/configuración/comportamiento con archivo:línea; (b) trazado de todos los llamadores (`grep`) de gateway, ledger, sizing, reservas y envío; (c) 16 pruebas adversariales con el código real importado sin modificarlo; (d) Monte Carlo de rachas/ruina; (e) rejilla de elegibilidad usando la función `size_long` real con `fractional_precision=0` (como `prepare()`).

Tests del ámbito ejecutados: `python3 -m pytest -q -p no:cacheprovider tests/test_gateway.py tests/test_risk.py tests/test_reservations.py tests/test_budget.py tests/test_qie_sizing.py tests/test_qie_risk_ledger.py tests/test_qie_paper_reservations.py tests/test_qie_paper_snapshots.py tests/test_qie_paper_readiness.py tests/test_qie_readiness_registry.py tests/test_qie_paper_config.py tests/test_qie_policy.py tests/test_qie_paper_orchestrator.py tests/test_qie_recommendation.py` → **144 passed, 51 subtests, 0,56 s**. Los tests pasan porque prueban cada pieza aislada; ninguno prueba la composición gateway→orquestador ni la liquidación.

## 2. Confirmación de restricciones contra el HEAD

Leyenda: OK = coincide; PARCIAL = existe pero no se aplica en todo el camino; NO = ausente o contradictorio.

| Restricción (ADR-0003/0004, brief) | Documento | Configuración | Comportamiento real | Estado |
|---|---|---|---|---|
| Capital 200 EUR | ADR-0003 tabla | policy.py:79 (`capital_minor=20_000`, validado :145-146); risk_ledger.py:11; runtime.py:150 | Equity del ledger = 200 + liquidaciones, pero nunca hay liquidaciones (QIE-AUD-601) | PARCIAL |
| Riesgo/operación 1 EUR | ADR-0003 | policy.py:80; reservations.py:87; recommendation.py:208; oms.py:203-208 | Aplicado sobre `(entry-stop)·qty·FX` en sizing (sizing.py:205-245); card/OMS verifican el número declarado, no el derivado (QIE-AUD-606); excluye costes/slippage/gaps (QIE-AUD-605) | PARCIAL |
| Riesgo abierto 2 EUR | ADR-0003; contrato reservas :4-5 | policy.py:81; reservations.py:102 | Reservas caducan con la recomendación, no con la posición (QIE-AUD-607); CLI pasa `current_open_risk_minor=0` (operator_cli.py:155-160) | PARCIAL (enmascarado por regla de 1 posición) |
| Pérdida diaria 3 EUR | ADR-0003 | policy.py:82; risk_ledger.py:12,174 | Ledger sin alimentación; stop "tras rebasar" permite 3,91 EUR (T02); día = fecha UTC (risk_ledger.py:158) | NO |
| Pérdida semanal 6 EUR | ADR-0003 | policy.py:83; risk_ledger.py:13,176 | Igual que diaria; semana lunes UTC (risk_ledger.py:159); 6,91 EUR posible | NO |
| Pausa drawdown 10 EUR | ADR-0003 | policy.py:84; risk_ledger.py:14,180 | Sin datos; sin procedimiento de reanudación (QIE-AUD-610) | NO |
| Hard stop 20 EUR | ADR-0003 | policy.py:85; risk_ledger.py:15,178 | Medido desde máximo (más estricto que desde capital) pero sin datos; 20,91 EUR posible con stop planificado | NO |
| Exposición bruta 80 % | ADR-0003 | policy.py:86; reservations.py:102 (16.000) | Preflight exige 0 posiciones (preflight.py:197-198) ⇒ bruto máx. ≈25 %; CLI pasa exposición bruta 0 | PARCIAL (más estricto) |
| Por símbolo 25 % (50 EUR) | ADR-0003 | policy.py:87; reservations.py:89; recommendation.py:209; oms.py:203-208 | Aplicado en sizing (liga casi siempre, §6); FX sin bandas puede anularlo (T07) | OK con reserva |
| Por sector 50 % | ADR-0003 | policy.py:88 | Solo en sizing con `current_sector_exposure_minor=0` fijo en CLI; no hay mapa de sectores | NO (inalcanzable por regla de 1 posición) |
| Máx. 4 posiciones | ADR-0003 | policy.py:89; sizing.py:200-203 | CLI pasa `open_positions=0`; preflight impone 0 posiciones previas ⇒ máx. 1 | PARCIAL (más estricto) |
| Long-only | ADR-0003/0004 | policy.py:90 | sizing.py:135, recommendation.py:166, oms.py:193; **gateway acepta SHORT** (gateway.py:179-186); check.py `allow_short` configurable | OK en camino paper |
| Sin margen/apalancamiento | ADR-0003 | policy.py:91 | Buying power USD ≥ nocional (preflight.py:182); no se comprueba que no se use margen (el buying power de una cuenta con margen puede superar el efectivo; no verificado con fuente en esta sesión) | PARCIAL |
| Sin overnight | ADR-0003 | policy.py:92 (flag) | Sin flatten ni time-stop; entrada day viva hasta cierre (QIE-AUD-602) | NO |
| Horario regular | ADR-0003/0004 | policy.py:104 | `extended_hours=False` (oms.py:239); `clock.is_open` (preflight.py:187) | OK |
| 1 acción entera | ADR-0004 :11 | — | `quantity` entera ≥1, no =1 (oms.py:199); sizing da hasta 11 acciones (T08) | NO / ambiguo |
| Bracket day limit | ADR-0004 | — | oms.py:230-244 | OK |
| EUR/USD verificable | ADR-0003 | sizing.py:117-127; operator_cli.py:117,145-153 | Procedencia (hash, available_at ≤ decisión) OK; sin edad máxima ni plausibilidad (T07) | PARCIAL |
| Live prohibido | ADR-0003/0004 | config.py:8-10,66-89; policy.py:116,179 | Camino QIE: OK. Camino heredado trader-broker: live "decisión del usuario" (trader-broker/SKILL.md:206; check.py:416-417, T13) | PARCIAL |
| Universo ≤25 | ADR-0003 | policy.py:96,162 | No auditado en profundidad (E05) | n/E |
| Gates certificación (n_eff 300, PF 1,3, DD 10R, IC>0, cost stress) | brief | recommendation.py:194-201 | Se comprueban valores declarados en la propuesta, verificados contra el artefacto QUANT_GATE solo por `metrics_hash` (operator_cli.py:126-133) | PARCIAL |

Discrepancias registradas como hallazgos: QIE-AUD-601, 602, 603, 604, 606, 607, 609, 612.

## 3. Reconstrucción de la cadena de riesgo real

```
propuesta JSON (operador)  --data_fresh/session_open/paper_authorization_hash auto-declarados-->
operator_cli._run_paper_dry
  ├─ risk_ledger.state()            (siempre 0 pérdidas: sin liquidaciones)         [601]
  ├─ readiness FX/CALENDAR/QUANT_GATE verificados por hash de artefacto
  ├─ SizingRequest(open_risk=0, gross=0, symbol=0, sector=0, positions=0)           [612]
  └─ paper_orchestrator.prepare
        ├─ sizing.size_long(fractional_precision=0)   ← único cálculo de riesgo
        ├─ risk_verdict = "PASS_RESEARCH" (literal)    ← gateway NUNCA llamado      [600]
        ├─ recommendation.build_card (gates sobre números declarados)               [606]
        └─ reservations.reserve (SQLite :memory: copia en dry-run)                  [607,608]
  └─ dry_run → broker_preflight (5 GET) → permit generado por código → preview      [611]
execution.submit_once  (existe y está testeado, NO cableado en CLI)
  → bracket limit day → (sin flatten, sin liquidación)                              [602,601]
```

## 4. ¿Es el Risk Gateway obligatorio, determinista y fail-closed?

- **Determinista**: sí, `gateway.evaluate` es pura, con snapshot inmutable y hash canónico (gateway.py:94-131).
- **Fail-closed dentro de su alcance**: mayormente sí (NaN/Inf, tz, futuro, spread cruzado, kill switch, riesgo diario desconocido ⇒ BLOCK). Defectos: TTL por defecto 900 s, acepta SHORT, no tiene límites (QIE-AUD-615).
- **Obligatorio**: **no**. No se invoca en ningún camino productivo (QIE-AUD-600). Los checks que el contrato le asigna (risk-gateway-v1.md:80-99) están dispersos o ausentes: precio vs stop/target y frescura de cotización en el momento de decisión no existen en el camino paper; concentración/correlación/liquidez no existen.

**Caminos alternativos que incrementan exposición sin gateway**

| Camino | Estado | Control que lo limita |
|---|---|---|
| `paper_orchestrator.execute` / `execution.submit_once` | Librería, no cableada en CLI | Preflight (0 posiciones/órdenes), reserva, risk_validator (ledger vacío), permit |
| Heredado trader-budget → trader-risk/check.py → trader-broker + alpaca-mcp-server (Claude Desktop) | Documentado y operable por un humano | Dos "sí" humanos; límites USD 50/150/75 %; live solo advierte (QIE-AUD-604) |
| `cancel-unfilled` (DELETE) | Cableado | Reduce riesgo; usa `execution_config(True, True)` auto-autorizado (QIE-AUD-611) |
| `recover` (GET + reconciliación) | Cableado | No envía órdenes; no liquida PnL |
| Reintentos | `submit_once` no reintenta; ambiguo ⇒ SUBMISSION_UNKNOWN (execution.py:78-89) | Correcto |
| Cambio de `--runtime-root` | Cableado | Reinicia kill switch y pérdidas (QIE-AUD-610) |
| Entrada manual en el panel de Alpaca | Fuera del repo | Preflight la detecta como posición/orden abierta y bloquea nuevas entradas (fail-closed) |

## 5. Reservas, TOCTOU, liberación, pérdidas, kill switch, límites y recuperación

- **Atomicidad**: `BEGIN IMMEDIATE` en ambos almacenes; 16 hilos con conexiones independientes nunca superan 2 EUR (T05: 3 aceptadas, 180 cent) y el `SQLiteReservationStore` tampoco (T15). Hipótesis de doble gasto **refutada**.
- **TOCTOU reserva/preflight/envío**: `submit_once` exige preflight ≤10 s (execution.py:61-63), revalida ledger y reserva, y `validate_and_bind` vincula la reserva al `intent_hash` de forma única; `register_intent` impide reutilizar el intent. Ventana residual: ≤10 s entre preflight y POST en la que el estado del broker puede cambiar por una acción externa; aceptable. Riesgo mayor: la reserva y el ledger no contienen la información correcta (QIE-AUD-601/607), así que la revalidación revalida datos vacíos.
- **Liberación**: `reservations.release` no tiene llamadores productivos; las reservas expiran por tiempo (QIE-AUD-607).
- **Realizadas vs no realizadas**: el ledger solo contempla realizadas y no recibe ninguna; las no realizadas no existen en el modelo. El contrato (risk-gateway-v1.md:57-58) exige ambas.
- **Riesgo desconocido**: sizing bloquea con `None` (sizing.py:178-182) pero el CLI nunca pasa `None`: pasa `0` para todo lo que no conoce (operator_cli.py:155-160). Es la conversión de "desconocido" a "cero" que el contrato prohíbe (risk-gateway-v1.md:63-64). Mitigado por "OMS vacío" (operator_cli.py:108) y preflight.
- **Kill switch**: unidireccional dentro del fichero (risk_ledger.py:132-137); sin disparo automático (PROTECTION_ERROR o SUBMISSION_UNKNOWN solo son blockers de panel, runtime.py:100-109); evitable con otro root (QIE-AUD-610).
- **Reseteo diario/semanal**: fecha UTC (risk_ledger.py:158-159). En horario regular coincide con la fecha de NY; el reseteo efectivo ocurre a las 19:00/20:00 ET (QIE-AUD-616).
- **Recuperación tras fallos**: `recovery.reconcile_all` reconcilia estados OMS y brackets; no liquida PnL ni libera reservas; las copias de seguridad verificadas existen solo para el `SQLiteReservationStore` (no usado en paper), no para `risk.sqlite3` ni `oms.sqlite3`.

## 6. Riesgo por operación vs pérdida real; divisa, liquidez, concentración, ruina

**Stop planificado ≠ pérdida máxima.** La pierna de protección es una orden stop a mercado (oms.py:243). Pérdida por posición de 50 EUR ante gap/halt (script `E06_ruin_simulation.py`):

| Gap | Pérdida | Múltiplo del riesgo planificado de 1 EUR |
|---|---|---|
| 2 % | 1,00 EUR | 1,0× |
| 5 % | 2,50 EUR | 2,5× (consume el día) |
| 10 % | 5,00 EUR | 5,0× (casi la semana) |
| 20 % | 10,00 EUR | 10× (pausa por drawdown) |
| 40 % | 20,00 EUR | 20× (hard stop en una operación) |

Como el riesgo real típico es 0,05-0,5 EUR (§7), el múltiplo frente al riesgo **real** es 2-10 veces mayor que en la tabla. Pérdida máxima teórica por posición: 50 EUR (25 % del capital) — y con overnight sin protección (QIE-AUD-602) esa cola deja de ser teórica.

- **Divisa**: exposición EUR/USD sobre ≤50 EUR durante minutos: irrelevante en PnL (variación diaria típica <1 % ⇒ <0,5 EUR por posición abierta). El riesgo FX relevante es **operativo**: un tipo erróneo anula todos los límites EUR a la vez (T07, QIE-AUD-609).
- **Liquidez**: política ≥20 M USD de volumen mediano y spread ≤20 pb (policy.py:99-100). Con 1 acción no hay impacto de mercado; el coste es el spread. No se comprueba spread en el momento de entrada (era tarea del gateway).
- **Concentración/correlación/sector**: con una sola posición a la vez, la concentración es total (100 % del riesgo en un nombre) pero el nocional está limitado a 50 EUR. Correlación y sector no están implementados en ninguna parte; con la regla actual de 1 posición no hacen falta, con 4 posiciones sí.
- **Riesgo sistemático/eventos**: no hay filtro de resultados, macro (CPI/FOMC) ni halts en el camino de riesgo (QIE-AUD-605).

**Rachas y ruina (Monte Carlo, 20.000 simulaciones, semilla 6)**. Modelo: objetivo 1,5R, slippage 0,1R en pérdidas, coste 0,1R por operación, cola 1 % con pérdidas de 2-6R, 2 operaciones/día, stops diario 3 EUR y semanal 6 EUR, p calibrado a la expectativa neta E. P = probabilidad de que el drawdown desde máximo alcance el umbral dentro de N operaciones:

| R (EUR) | E (R) | N | P(DD≥10 EUR) | P(DD≥20 EUR) | P&L mediano |
|---|---|---|---|---|---|
| 1,00 | −0,10 | 300 | 1,00 | 0,95 | −15,5 |
| 1,00 | 0,00 | 300 | 0,99 | 0,72 | −5,8 |
| 1,00 | +0,05 | 300 | 0,98 | 0,55 | +7,7 |
| 1,00 | +0,10 | 300 | 0,95 | 0,36 | +26,1 |
| 1,00 | +0,20 | 300 | 0,83 | 0,13 | +59,1 |
| 0,50 | 0,00 | 300 | 0,72 | 0,17 | −0,1 |
| 0,50 | +0,10 | 300 | 0,37 | 0,02 | +14,9 |
| 0,25 | −0,10 | 300 | 0,57 | 0,03 | −7,6 |
| 0,25 | 0,00 | 300 | 0,16 | 0,00 | +0,1 |
| 0,25 | +0,10 | 300 | 0,02 | 0,00 | +7,5 |

(Tabla completa con N=600 en `/tmp/qie-audit-E06/E06_ruin_simulation.json`; sensibilidad a la cola: con R=1, E=0, subir la cola a 5 % de pérdidas de 3-10R lleva P(DD≥20) de 0,69 a 0,92.)

Lectura: con R=1 EUR la pausa de 10 EUR (=10R, igual que el gate "DD máx. 10R") salta casi con certeza antes de 300 operaciones **aunque la estrategia sea buena** (E=+0,1R ⇒ 95 %). Con el R real típico (0,25 EUR) los límites EUR casi nunca saltan aunque la estrategia pierda (E=−0,1R ⇒ hard stop 3 %). Los límites EUR están mal escalados respecto a la muestra de certificación (QIE-AUD-614). Deben expresarse en R además de en EUR y complementarse con una regla secuencial (CUSUM/SPRT) sobre R.

## 7. Compatibilidad 200 EUR / 1 acción entera / 50 EUR / 1 EUR con las estrategias

Fórmulas (con f = EUR por USD): `qty = floor(min(100 / ((E−S)·f·100), 5000 / (E·f·100)))`. Una acción exige `E ≤ 50/f` y `E−S ≤ 1/f`.

| f (USD→EUR) | Precio máx. por acción | Distancia de stop máx. (1 acción) |
|---|---|---|
| 0,85 | 58,82 USD | 1,176 USD |
| 0,90 | 55,56 USD | 1,111 USD |
| 0,95 | 52,63 USD | 1,053 USD |

Resultado de la rejilla con `size_long` real (script `E06_universe_eligibility.py`): **para stops < 2 % del precio el límite que liga es 50 EUR por símbolo, no el riesgo de 1 EUR**. El riesgo real queda entre 3 y 50 céntimos con stops de 0,1-1 %, y varía con el redondeo a acciones enteras (5 USD → 10-11 acciones; 20 USD → 2; 30-55 USD → 1). Por encima de ≈53-59 USD el instrumento es inoperable; con stops ≥3 % los precios >30-40 USD también.

Geometría de stops de las estrategias (strategies.py): ORB stop = punto medio del rango de 15 min (:255); VWAP pullback stop = min(low, VWAP−ATR/2) (:312); reversión stop = low − 0,25·ATR (:349). El coste en R es `C_bps / stop_bps` y **no depende del capital**. Escenarios (distancias de stop declaradas como supuestos, **no medidas**):

| Estrategia | Stop supuesto | Coste 5 pb | Coste 10 pb | Coste 20 pb |
|---|---|---|---|---|
| ORB | 40-100 pb | 0,05-0,12 R | 0,10-0,25 R | 0,20-0,50 R |
| VWAP pullback | 10-40 pb | 0,12-0,50 R | 0,25-1,00 R | 0,50-2,00 R |
| Reversión a la media | 8-30 pb | 0,17-0,62 R | 0,33-1,25 R | 0,67-2,50 R |

**Universo elegible estimado**: acciones/ETF de EE. UU. con precio entre 5 USD (suelo de policy.py:97) y ≈53-59 USD, volumen mediano ≥20 M USD, spread ≤20 pb, activos, negociables y, por política, fraccionables (QIE-AUD-617). Quedan fuera los ETF índice de referencia de mayor liquidez (SPY, QQQ, IWM, DIA cotizan muy por encima de 59 USD; dato de conocimiento general **no verificado hoy con una fuente**, pues la herramienta de lectura web no estaba disponible). No he podido obtener precios ni ATR observables: WebSearch devolvió solo títulos y WebFetch estaba bloqueado por límite de uso. **No doy un número de instrumentos**; la estimación debe hacerse con los datos IEX que el proyecto ya descarga (procedimiento en §8, criterio A7).

**Señales ejecutables**: `N_exec/sesión = Σ_símbolos señales × P(precio ≤ cap) × P(stop ≤ 1/f·acciones) × P(sin posición abierta) × P(gates)`. La regla de una posición a la vez (preflight.py:195-198) y la vida de 10-15 min de las señales hacen que el máximo práctico sea de pocas operaciones por sesión. Para detectar E=+0,1R con desviación de ≈1,2R por operación (α=5 % unilateral, potencia 50 %) hacen falta n ≈ (1,645·1,2/0,1)² ≈ 390 operaciones; a 0,5-1 operación por sesión eso son **390-780 sesiones (≈1,5-3 años)**. La revisión a 60 sesiones aporta como mucho ≈60 operaciones (error estándar ≈0,15R): no distingue E=+0,1R de E=0.

**Prudente vs inviable**:
- *Prudente (mantener)*: 50 EUR por símbolo, long-only, sin margen, una posición a la vez en v1, live prohibido.
- *Inútil (no liga)*: 1 EUR de riesgo por operación con stops intradía <2 %. El riesgo real ya es 5-50 céntimos.
- *Inviable para VWAP/reversión*: costes de 0,25-1,25 R con stops de 8-40 pb hacen casi imposible una expectativa neta positiva. Para ORB es viable si los costes reales son ≤10 pb.
- *Inviable para inferencia en EUR*: el P&L en EUR es una suma mal ponderada de R heterogéneos; evaluar en R.
- Aumentar el capital **no** arregla el coste en R (independiente del capital); solo amplía el universo por precio. No se recomienda sin evidencia (§7 del encargo).

## 8. Escenarios de estrés y criterios cuantitativos de aceptación (propuesta)

| ID | Escenario | Criterio de aceptación |
|---|---|---|
| A1 | Snapshot con kill switch, cotización > TTL, precio ≤ stop o ≥ target, SHORT, sesión cerrada | `prepare()` devuelve NO_TRADE/BLOCK en 100 % de los casos; risk_decision_hash = GatewayDecision.snapshot_hash |
| A2 | Pérdida realizada 2,99/5,99/9,99/19,99 EUR + nueva señal | Riesgo nuevo ≤ presupuesto restante; pérdida al stop ≤ límite en 100 % de los estados (test de propiedad) |
| A3 | Cierre de bracket en stop/target con FX del cierre | Settlement registrado una vez; ledger refleja el PnL ±1 céntimo; posición cerrada sin settlement ⇒ BLOCK |
| A4 | Reloj simulado 15:45-16:00 ET con posición y entrada viva | Entrada cancelada a T-15; posición plana a T-10; si no, kill switch a T-2; 0 posiciones a 16:00 |
| A5 | Gap de 5/10/20/40 % y halt de 30 min sobre posición abierta | Pérdida simulada registrada; pausa/kill switch automáticos según límites; informe de incidencia |
| A6 | FX 0,0001 / 100 / 400 días / inversión EUR↔USD | BLOCK FX_INVALID; nocional ≤ tope absoluto en USD |
| A7 | Universo: 60 sesiones IEX de los 25 candidatos | Informe con % de señales con precio ≤ cap, distribución de stop_bps, spread medio y coste en R; métrica de aceptación: mediana del coste ≤0,2 R |
| A8 | 16 procesos reservando a la vez; reinicio entre reserva y bind; restauración de backup | Riesgo agregado ≤2 EUR; replay rechazado tras reinicio; restauración no reabre reservas consumidas |
| A9 | Nuevo `--runtime-root` con OMS/broker no vacíos | BLOCK por ledger no anclado |
| A10 | Camino heredado con `paper: false` | BLOCK, no advertencia |
| A11 | Monte Carlo con la distribución empírica de R paper | P(alcanzar hard stop antes de n=390 \| E=+0,1R) ≤10 % y P(no parar \| E=−0,1R) ≤10 %; calibrar los límites en R para cumplir ambas |


## 9. Hallazgos

| ID | Sev. | Estado | Título |
|---|---|---|---|
| QIE-AUD-600 | P0 | confirmado | El Risk Gateway no se invoca en el camino recomendación->OMS: el veredicto PASS_RESEARCH está codificado |
| QIE-AUD-601 | P1 | confirmado | El risk ledger nunca recibe liquidaciones: stops diario/semanal/drawdown/hard stop son inoperantes |
| QIE-AUD-602 | P1 | confirmado | No existe cierre intradía: la operativa puede quedar overnight (bracket day sin flatten ni time-stop) |
| QIE-AUD-603 | P1 | confirmado | Los límites de pérdida son 'stop tras rebasar', no presupuesto restante: se puede superar 3/6/10/20 EUR con stops planificados |
| QIE-AUD-604 | P1 | confirmado | Camino heredado trader-budget/trader-risk/trader-broker permite órdenes (incluso live) fuera del Risk Gateway QIE con límites en USD 50/150/75 % |
| QIE-AUD-605 | P1 | confirmado | Riesgo planificado ≠ pérdida máxima: el presupuesto no incluye costes, slippage, gaps ni halts; pérdida posible hasta 50 EUR por posición |
| QIE-AUD-606 | P2 | confirmado | build_card y build_intent no recalculan risk_minor/notional_minor desde precios y cantidad |
| QIE-AUD-607 | P2 | confirmado | Las reservas de riesgo caducan con la recomendación y nunca se liberan/cierran con la posición: el límite agregado de 2 EUR no mide el riesgo abierto |
| QIE-AUD-608 | P2 | confirmado | La implementación de reservas usada en paper no es el adaptador aprobado en ADR-0002 |
| QIE-AUD-609 | P2 | confirmado | FX sin antigüedad máxima, sin bandas de plausibilidad y sin tope absoluto en USD |
| QIE-AUD-610 | P2 | confirmado | Kill switch y pérdidas dependen de un fichero en un runtime root configurable; sin anclaje, sin backup y sin procedimiento de reanudación de la pausa |
| QIE-AUD-611 | P2 | confirmado | Autorizaciones auto-declaradas: execution_config(True, True), paper_program_authorized + cualquier hash, frase de permiso generada por código, owner_authorized=True fijo |
| QIE-AUD-612 | P2 | confirmado | Restricciones aprobadas vs comportamiento: '1 acción' no impuesta, 4 posiciones/80 %/sector inalcanzables o no aplicados, exposiciones fijadas a 0 en CLI, límites duplicados en ≥6 sitios |
| QIE-AUD-613 | P2 | probable | 200 EUR/acción entera/50 EUR/1 EUR: el riesgo de 1 EUR casi nunca liga; R real heterogéneo (0,03-0,99 EUR) y costes de 0,1-2,5 R según estrategia |
| QIE-AUD-614 | P2 | probable | Límites EUR mal escalados respecto a la muestra de certificación: con R=1 EUR el hard stop (20R) se alcanza con alta probabilidad antes de 300 operaciones incluso con expectativa positiva |
| QIE-AUD-615 | P3 | confirmado | Gateway de referencia: TTL 900 s, acepta SHORT, sin límites; ReservationBook confía en el texto del veredicto |
| QIE-AUD-616 | P3 | confirmado | Día de riesgo en UTC y check.py fail-open sin marcas de tiempo |
| QIE-AUD-617 | P3 | confirmado | Universo exige 'fractionable' aunque paper v1 usa acciones enteras |

### QIE-AUD-600 — El Risk Gateway no se invoca en el camino recomendación->OMS: el veredicto PASS_RESEARCH está codificado

- **Experto**: E06
- **Categoría**: Risk Gateway / bypass
- **Severidad**: P0
- **Estado**: confirmado
- **Confianza**: alta: lectura inequívoca + reproducción T01; grep muestra que trader-risk/gateway.py solo lo importan tests/test_gateway.py
- **Ubicación**: qie-paper/paper_orchestrator.py:94-134 (literal en :123); trader-risk/gateway.py:134-190; docs/adr/0004-paper-program-authorization.md:21-23; docs/contracts/risk-gateway-v1.md:44-46,80-99
- **Fragmento**:

```
item = modules["recommendation"].RecommendationInput(
    ...
    proposal.feature_vector_hash, "PASS_RESEARCH", risk_decision_hash,
    sizing_hash, reservation_id, ...)
```
- **Esperado**: Contrato y ADR-0004: el Risk Gateway es la autoridad exclusiva que convierte una recomendación en OrderIntent y no puede eludirse; el veredicto debe derivar de evaluar un snapshot inmutable (cotización fresca, sesión, kill switch, riesgo diario conocido, límites, concentración).
- **Real**: prepare() fija risk_verdict='PASS_RESEARCH' y risk_decision_hash = hash(sizing). gateway.evaluate() no es llamado por ningún módulo productivo. Un snapshot que el gateway bloquea (kill switch activo, cotización de 20 min) produce igualmente una card READY_FOR_OWNER_PAPER_APPROVAL.
- **Causa raíz**: El gateway se desarrolló como núcleo de investigación aislado y la composición paper se construyó sobre sizing+reservas sin integrarlo; el contrato 'risk_verdict' quedó como campo de texto.
- **Impacto técnico**: No existe validación determinista de frescura de cotización, precio vs stop/target, sesión ni estado de trading en el punto de decisión; los checks 7 del contrato (límites, concentración, correlación, liquidez) no existen en ningún sitio.
- **Impacto financiero**: Hoy exposición 0: operator_cli no cablea paper_orchestrator.execute()/execution.submit_once(). Si se cablea, una orden paper podría salir con señal ya invalidada (precio bajo stop o sobre target) o con datos obsoletos; pérdida acotada por 50 EUR nominales/posición.
- **Impacto operativo**: Cualquier promoción a paper basada en el estado actual violaría ADR-0004 ('no bypassing the Risk Gateway'). docs/status/first-paper-readiness.md declara 'Risk reservation READY_MECHANICALLY', lo que puede inducir a creer que la cadena de riesgo está completa.
- **Evidencia interna**: grep -rln gateway --include=*.py -> solo trader-risk/gateway.py, trader-risk/reservations.py (comentario) y tests/test_gateway.py; T01 del script E06.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T01)
- **Solución propuesta**: Invocar gateway.evaluate() dentro de prepare() con un RiskSnapshot construido a partir de la cotización del stream (bid/ask, event/received time) y del ledger; usar decision.snapshot_hash como risk_decision_hash; abortar si verdict != PASS_RESEARCH/PASS_PAPER; ampliar el gateway con límites agregados (abierto, diario restante, exposición, posiciones) y rechazar SHORT.
- **Alternativas**: Mover todos los checks a un único módulo 'risk_gateway' en qie-paper y retirar trader-risk/gateway.py; o mantener el gateway como librería pura y exigir su hash firmado en build_card.
- **Riesgo de la solución**: Medio: cambia la firma de prepare() y los tests de orquestación; puede bloquear dry-runs actuales que hoy pasan sin cotización.
- **Esfuerzo**: M
- **Dependencias**: Snapshot de cotización del stream; QIE-AUD-601 (ledger); QIE-AUD-603.
- **Criterios de aceptación**: Ningún literal de veredicto en código productivo; build_card rechaza risk_decision_hash que no corresponda a un GatewayDecision verificable; test: kill switch, cotización > TTL, precio <= stop, SHORT -> card NO_TRADE/BLOCK.
- **Test de regresión**: Test de integración prepare() con gateway real y casos adversariales del contrato (matriz mínima risk-gateway-v1.md:124-134).

### QIE-AUD-601 — El risk ledger nunca recibe liquidaciones: stops diario/semanal/drawdown/hard stop son inoperantes

- **Experto**: E06
- **Categoría**: Pérdidas realizadas / kill switch
- **Severidad**: P1
- **Estado**: confirmado
- **Confianza**: alta: record_settlement solo se llama en tests; no hay conversión fills->PnL EUR (T03)
- **Ubicación**: qie-paper/risk_ledger.py:118-129,140-185; qie-paper/execution.py:120-139; qie-paper/bracket_reconciliation.py:88-110; qie-paper/recovery.py:18-40
- **Fragmento**:

```
def record_settlement(connection, recommendation_hash, session_date,
                      realized_pnl_minor, occurred_at):
    ...
# sin llamadores fuera de tests/test_qie_risk_ledger.py
```
- **Esperado**: Cada cierre (fill de stop/take-profit/flatten) debe convertirse a PnL realizado en EUR con FX point-in-time y costes, registrarse una sola vez y alimentar state(); el estado debe incluir además pérdida no realizada y riesgo abierto.
- **Real**: Nada produce SETTLEMENT. state() siempre devuelve daily=weekly=drawdown=0 y execution_allowed=True salvo kill switch manual. performance.record_outcome existe pero no alimenta el ledger.
- **Causa raíz**: La reconciliación bracket guarda fills de piernas en el OMS pero no se ha implementado el paso de liquidación ni la valoración en EUR.
- **Impacto técnico**: Los límites 3/6/10/20 EUR son decorativos; el panel muestra pérdidas 0 aunque haya pérdidas reales.
- **Impacto financiero**: Pérdidas acumuladas sin freno automático más allá del 'una posición a la vez' que impone el preflight; el hard stop de 20 EUR no se activaría nunca.
- **Impacto operativo**: Falsa sensación de control en dashboard (runtime.py:120-127).
- **Evidencia interna**: grep record_settlement; T03.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T03)
- **Solución propuesta**: Implementar settlement en la reconciliación bracket/recovery: al detectar pierna FILLED o posición cerrada, calcular (precio_salida-precio_entrada)*qty*FX_salida - costes, registrar con entity_id=recommendation_hash; bloquear nuevas entradas si hay posición cerrada sin liquidar (riesgo desconocido).
- **Alternativas**: Derivar PnL desde /v2/account (equity) diario como control cruzado.
- **Riesgo de la solución**: Bajo-medio
- **Esfuerzo**: M
- **Dependencias**: FX point-in-time al cierre; QIE-AUD-602.
- **Criterios de aceptación**: Tras simular cierre en stop de -0,92 EUR, state() refleja daily_loss=92; posición cerrada sin settlement => execution_allowed=False.
- **Test de regresión**: Test end-to-end shadow: entry fill -> stop fill -> settlement -> ledger -> preflight bloquea al superar 300.

### QIE-AUD-602 — No existe cierre intradía: la operativa puede quedar overnight (bracket day sin flatten ni time-stop)

- **Experto**: E06
- **Categoría**: Overnight / gap
- **Severidad**: P1
- **Estado**: confirmado
- **Confianza**: alta para la ausencia de cierre (lectura de código: ningún módulo qie-paper envía ventas de cierre ni cancela al final de sesión); media sobre el comportamiento exacto de las piernas 'day' en Alpaca (documentación no accesible en esta sesión)
- **Ubicación**: qie-paper/oms.py:230-244; qie-paper/preflight.py:187; qie-paper/execution.py:142-157; qie-research/policy.py:92,156-157
- **Fragmento**:

```
"type": "limit", "limit_price": intent.limit_price,
"time_in_force": "day", "extended_hours": False,
"order_class": "bracket", ...
# no hay flatten/close/time-stop en qie-paper
```
- **Esperado**: Sin overnight (ADR-0003): cancelar la entrada no ejecutada y cerrar cualquier posición antes del cierre (p. ej. 15:50 ET), con reconciliación y alarma si falla.
- **Real**: La orden de entrada es limit day: permanece viva hasta el cierre aunque la recomendación caduque a los 10-15 min (la caducidad solo se comprueba antes del envío). No hay flatten. Si las piernas 'day' caducan al cierre, la posición queda overnight sin protección; si persisten, queda overnight protegida pero violando la política. allow_overnight=False solo se valida como flag.
- **Causa raíz**: La política se codificó como booleano y el ciclo de vida de la posición se delegó a la bracket.
- **Impacto técnico**: Riesgo de gap overnight sin stop (o con stop ejecutado a precio de apertura).
- **Impacto financiero**: Sobre 50 EUR nominales: gap -10 % = 5 EUR (5x el riesgo planificado y > límite diario); -40 % = 20 EUR (alcanza el hard stop en una sola operación).
- **Impacto operativo**: Preflight bloquea nuevas entradas mientras haya posición (fail-closed para entradas), pero la exposición existente no se gestiona.
- **Evidencia interna**: Lectura de oms.py, execution.py, recovery.py; grep 'flat|close|overnight' en qie-paper sin resultados relevantes.
- **Evidencia externa**: https://forum.alpaca.markets/t/bracket-limit-order-time-in-force-applies-to-tp-and-sl-orders-too/7334 (no accedido: solo título en resultados de búsqueda)
- **Reproducción**: grep -rn -i 'flat\|overnight\|close_all' qie-paper/*.py
- **Solución propuesta**: Supervisor de sesión: a T-15 min cancelar entradas no ejecutadas; a T-10 min cerrar posición con orden marketable limit y cancelar piernas; reintentos y kill switch si no queda plano a T-2 min; usar caducidad de broker para la entrada (cancelar al expirar la recomendación).
- **Alternativas**: Usar órdenes con TIF ioc/fok para la entrada (si Alpaca lo admite en bracket) o replace de TIF; time-stop por estrategia.
- **Riesgo de la solución**: Medio: órdenes de cierre son nuevas órdenes y requieren su propio camino de riesgo (reducción de riesgo permitida).
- **Esfuerzo**: M
- **Dependencias**: OMS: estado de cierre; QIE-AUD-601.
- **Criterios de aceptación**: En simulación shadow, ninguna posición persiste tras 15:58 ET; entrada no ejecutada cancelada en <= 60 s tras expires_at.
- **Test de regresión**: Test de reloj simulado con posición abierta a 15:49 ET -> se genera intent de cierre y bloqueo de nuevas entradas.

### QIE-AUD-603 — Los límites de pérdida son 'stop tras rebasar', no presupuesto restante: se puede superar 3/6/10/20 EUR con stops planificados

- **Experto**: E06
- **Categoría**: Límites diarios/semanales/drawdown
- **Severidad**: P1
- **Estado**: confirmado
- **Confianza**: alta: reproducido T02 con sizing real
- **Ubicación**: qie-research/sizing.py:188-211; qie-paper/risk_ledger.py:174-181
- **Fragmento**:

```
if request.current_daily_loss_minor >= risk_policy.max_daily_loss_minor: NO_TRADE
...
available_risk = min(risk_policy.max_trade_risk_minor,
    risk_policy.max_open_risk_minor - request.current_open_risk_minor)
```
- **Esperado**: El riesgo nuevo debe limitarse a min(1 EUR, 2 EUR - abierto, 3 EUR - pérdida diaria - abierto, 6 EUR - semanal - abierto, 10/20 EUR - drawdown - abierto).
- **Real**: Con pérdida diaria 2,99 y semanal 5,99 EUR se dimensiona una operación de 0,92 EUR: pérdida al stop 3,91/6,91 EUR. Igual con drawdown 19,99 -> 20,91 EUR > hard stop. Además pérdidas no realizadas no cuentan.
- **Causa raíz**: Los límites se modelan como interruptores sobre pérdida realizada, no como restricciones en la ecuación de sizing.
- **Impacto técnico**: Las cifras aprobadas no son máximas ni siquiera en ausencia de gaps.
- **Impacto financiero**: Exceso hasta +1 EUR (≈+33 % del límite diario) por evento normal; más con slippage/gap.
- **Impacto operativo**: Incumplimiento literal de ADR-0003.
- **Evidencia interna**: T02.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T02)
- **Solución propuesta**: Añadir a available_risk los presupuestos restantes (diario, semanal, drawdown pause, hard stop) menos riesgo abierto y riesgo de cola (buffer de slippage).
- **Alternativas**: Reducir el tamaño a 0 cuando el presupuesto restante < riesgo mínimo de 1 acción.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: QIE-AUD-601
- **Criterios de aceptación**: Propiedad: para todo estado, pérdida_realizada + riesgo_abierto + riesgo_nuevo <= límite de cada horizonte.
- **Test de regresión**: Test parametrizado sobre sizing con estados frontera (299, 599, 999, 1999).

### QIE-AUD-604 — Camino heredado trader-budget/trader-risk/trader-broker permite órdenes (incluso live) fuera del Risk Gateway QIE con límites en USD 50/150/75 %

- **Experto**: E06
- **Categoría**: Caminos alternativos / live
- **Severidad**: P1
- **Estado**: confirmado
- **Confianza**: alta: SKILL.md y check.py legibles; T13 reproduce PASS en cuenta LIVE
- **Ubicación**: trader-risk/check.py:71-78,416-417; trader-budget/size.py:62-85; trader-budget/config.example.json; trader-broker/SKILL.md:20-31,196-206; trader-broker/claude_desktop_config.example.json
- **Fragmento**:

```
DEFAULTS = {"max_position_pct": 75, "max_order_usd": 4000,
  "max_loss_per_trade_usd": 50, "max_daily_loss_usd": 150, ...}
if not c.get("paper", True):
    top_warn.append("LIVE account ... real money")
```
- **Esperado**: Un único camino hacia el broker, con límites EUR de ADR-0003 y live imposible.
- **Real**: El paquete heredado guía a Claude Desktop + alpaca-mcp-server para colocar órdenes con dos 'sí' humanos; trader-risk/check.py aplica defaults de 50 USD/operación, 150 USD/día, 75 % por posición, presupuesto ejemplo 5.000 USD, y 'live' solo genera advertencia; SKILL.md: 'Going live is the user's own decision'.
- **Causa raíz**: Herencia de day-trader-skill sin retirar ni aislar.
- **Impacto técnico**: Dos sistemas de riesgo incompatibles conviven en el mismo repositorio y la misma cuenta Alpaca potencial.
- **Impacto financiero**: Exposición potencial muy superior al capital autorizado (hasta 4.000 USD por orden con la config ejemplo) y con dinero real si el usuario cambia ALPACA_PAPER_TRADE.
- **Impacto operativo**: Confusión de operador; posiciones abiertas por esta vía bloquearían el preflight QIE (fail-closed) pero no estarían limitadas por él.
- **Evidencia interna**: T13; lectura de SKILL.md.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T13)
- **Solución propuesta**: Retirar o archivar trader-broker/trader-budget/trader-risk check.py del árbol QIE, o forzar sus defaults a la política QIE y convertir 'paper': false en BLOCK; documentar que no se use la misma cuenta Alpaca.
- **Alternativas**: Mantener los módulos heredados en un repositorio aparte.
- **Riesgo de la solución**: Bajo (código heredado no usado por QIE)
- **Esfuerzo**: S
- **Dependencias**: Decisión del propietario.
- **Criterios de aceptación**: No existe en el árbol QIE ningún camino que genere órdenes con límites distintos a ADR-0003; test que falla si 'paper': false no bloquea.
- **Test de regresión**: Test de repo: check.py con paper=false => BLOCK; defaults == policy.

### QIE-AUD-605 — Riesgo planificado ≠ pérdida máxima: el presupuesto no incluye costes, slippage, gaps ni halts; pérdida posible hasta 50 EUR por posición

- **Experto**: E06
- **Categoría**: Riesgo de gap/slippage/eventos
- **Severidad**: P1
- **Estado**: confirmado
- **Confianza**: alta para la ausencia en código (sizing-v1.md:18-19 lo admite); magnitudes son escenarios
- **Ubicación**: qie-research/sizing.py:226-245; docs/contracts/sizing-v1.md:18-20; qie-paper/oms.py:242-243
- **Fragmento**:

```
risk_per_share_minor = (entry - stop) * fx * Decimal("100")
# stop_loss: {"stop_price": ...}  -> orden stop a mercado
```
- **Esperado**: Riesgo reservado = (entry - stop + slippage esperado + buffer de gap) * qty * FX + costes; filtros de eventos (resultados, macro), halts y LULD; límite de pérdida por evento extremo.
- **Real**: La pierna de stop es stop-market: en gap/halt se ejecuta al primer precio disponible. No hay filtro de eventos corporativos en el camino de riesgo. Con 1 posición de ≤50 EUR, pérdidas: gap 5 % = 2,5 EUR; 10 % = 5 EUR; 40 % = 20 EUR (=hard stop).
- **Causa raíz**: El modelo de riesgo asume ejecución exacta del stop.
- **Impacto técnico**: Las métricas en R y los límites EUR infraestiman la cola.
- **Impacto financiero**: Un evento puede consumir el límite semanal o el hard stop en una operación.
- **Impacto operativo**: Necesidad de procedimiento de incidencia por fallo de stop.
- **Evidencia interna**: E06_ruin_simulation.py (tabla de gaps y sensibilidad a cola).
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_ruin_simulation.py
- **Solución propuesta**: Añadir buffer de slippage (p. ej. max(2 ticks, k·spread)) y coste de ida y vuelta al riesgo reservado; excluir sesiones con eventos programados del símbolo; límite de nominal por símbolo derivado del gap histórico (p. ej. percentil 99 de gap intradía/overnight).
- **Alternativas**: Stop-limit (riesgo de no ejecución) o ETF amplios únicamente.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: M
- **Dependencias**: Datos de eventos (fuente gratuita), QIE-AUD-602.
- **Criterios de aceptación**: Riesgo reservado incluye costes; backtest de estrés con gaps históricos sin superar 3 EUR/día en p99.
- **Test de regresión**: Test unitario: risk_minor >= (entry-stop+buffer)*qty*FX + costes.

### QIE-AUD-606 — build_card y build_intent no recalculan risk_minor/notional_minor desde precios y cantidad

- **Experto**: E06
- **Categoría**: Integridad de límites
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: T09 (risk declarado 50 cent con riesgo real 920 cent -> READY e intent válido)
- **Ubicación**: qie-paper/recommendation.py:175-210; qie-paper/oms.py:195-208
- **Fragmento**:

```
(item.risk_minor > 0 and item.risk_minor <= 100, "RISK_LIMIT_EXCEEDED"),
(item.notional_minor > 0 and item.notional_minor <= 5000, "SYMBOL_LIMIT_EXCEEDED"),
```
- **Esperado**: Los topes de 1 EUR/50 EUR deben verificarse sobre valores derivados ((entry-stop)*qty*FX y entry*qty*FX).
- **Real**: Se verifican números declarados por el llamador; la coherencia solo existe si el llamador es prepare().
- **Causa raíz**: Los topes se aplicaron a campos de entrada en lugar de a magnitudes derivadas.
- **Impacto técnico**: Defensa en profundidad ausente en las capas OMS/recommendation.
- **Impacto financiero**: Un llamador erróneo podría enviar riesgo 18x superior.
- **Impacto operativo**: Bajo hoy (único llamador correcto).
- **Evidencia interna**: T09.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T09)
- **Solución propuesta**: Pasar FX hash/tasa en la card y recomputar en build_card y build_intent; rechazar discrepancias > 1 cent.
- **Alternativas**: Firmar sizing_decision y verificar hash.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: QIE-AUD-609
- **Criterios de aceptación**: build_card rechaza risk_minor inconsistente.
- **Test de regresión**: Test con risk_minor falseado -> NO_TRADE.

### QIE-AUD-607 — Las reservas de riesgo caducan con la recomendación y nunca se liberan/cierran con la posición: el límite agregado de 2 EUR no mide el riesgo abierto

- **Experto**: E06
- **Categoría**: Reservas / riesgo abierto
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: T04 (4 reservas de 1 EUR aceptadas en 18 min); release() sin llamadores productivos
- **Ubicación**: qie-paper/reservations.py:96-103,188-213; qie-paper/paper_orchestrator.py:129-133
- **Fragmento**:

```
WHERE status IN ('ACTIVE', 'BOUND') AND expires_at >= ?
...
if active[0] + risk_minor > 200 or active[1] + notional_minor > 16000:
```
- **Esperado**: Una reserva BOUND debe permanecer activa mientras exista orden o posición y liberarse solo al liquidar (settlement).
- **Real**: La reserva caduca en expires_at de la recomendación (≈5-15 min) aunque la posición siga abierta horas; el contador de riesgo abierto vuelve a 0.
- **Causa raíz**: Ciclo de vida de reserva no enlazado con OMS/posición.
- **Impacto técnico**: Hoy enmascarado por el preflight (0 posiciones y 0 órdenes abiertas), que limita a 1 posición; en cuanto se permitan 2-4 posiciones el límite de 2 EUR sería ineficaz.
- **Impacto financiero**: Potencial 4 EUR+ de riesgo abierto con 4 posiciones.
- **Impacto operativo**: Conteo de riesgo abierto erróneo en panel.
- **Evidencia interna**: T04.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T04)
- **Solución propuesta**: Estados BOUND->OPEN->SETTLED; la caducidad solo aplica a ACTIVE no vinculada; liberar en settlement.
- **Alternativas**: Calcular riesgo abierto desde posiciones del broker × distancia al stop.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: QIE-AUD-601
- **Criterios de aceptación**: Reserva BOUND con posición abierta cuenta en el agregado hasta settlement.
- **Test de regresión**: Test: reservar, bind, avanzar reloj > expires_at, nueva reserva que excede 200 -> rechazo.

### QIE-AUD-608 — La implementación de reservas usada en paper no es el adaptador aprobado en ADR-0002

- **Experto**: E06
- **Categoría**: Reservas / gobierno
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: lectura
- **Ubicación**: qie-paper/reservations.py:36-218 vs trader-risk/reservations.py:567-985; docs/adr/0002-reservation-storage-backend.md:24-27,55-75
- **Fragmento**:

```
connection.execute("""CREATE TABLE IF NOT EXISTS paper_risk_reservations (...row_hash TEXT NOT NULL)""")
```
- **Esperado**: Un único almacén de reservas conforme a tests/reservation_store_contract.py (cadena hash, idempotencia, autorización de un uso).
- **Real**: qie-paper usa una tabla mutable (UPDATE de estado) con row_hash por fila, sin cadena de eventos ni suite de conformidad; trader-risk SQLiteReservationStore (aprobado) no se usa en el camino paper. release() acepta estados terminales distintos de RELEASED sin registrar motivo.
- **Causa raíz**: Evolución paralela.
- **Impacto técnico**: Garantías del ADR (append-only, replay) no aplican a lo que realmente se usa.
- **Impacto financiero**: Bajo directo.
- **Impacto operativo**: Doble mantenimiento.
- **Evidencia interna**: Lectura; T05/T15 muestran que ambos son atómicos bajo concurrencia (control correcto).
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T05,T15)
- **Solución propuesta**: Unificar en un adaptador que cumpla el contrato, con eventos append-only.
- **Alternativas**: Documentar formalmente el modelo débil de qie-paper.
- **Riesgo de la solución**: Medio
- **Esfuerzo**: M
- **Dependencias**: QIE-AUD-607
- **Criterios de aceptación**: El camino paper pasa reservation_store_contract.
- **Test de regresión**: Ejecutar el contrato contra el adaptador usado.

### QIE-AUD-609 — FX sin antigüedad máxima, sin bandas de plausibilidad y sin tope absoluto en USD

- **Experto**: E06
- **Categoría**: Riesgo de divisa
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: T07 (FX de 400 días aceptado; FX 0,0001 => 12.500 acciones / 500.000 USD)
- **Ubicación**: qie-research/sizing.py:117-127; qie-research/ecb_fx.py:95-102; qie-paper/paper_orchestrator.py:110-112
- **Fragmento**:

```
or available_at > decision_at
...
return _decimal(fx_rate.quote_per_base, "FX rate", Decimal("0"), strict=True)
```
- **Esperado**: FX con edad máxima (p. ej. ≤ 4 días hábiles BCE), banda de plausibilidad (p. ej. 0,7-1,3 USD->EUR y variación diaria < 5 %) y tope de nominal en USD independiente del FX.
- **Real**: Solo se exige available_at <= decision_at; rate_at toma el último disponible sin edad; los topes de 50/160 EUR se calculan con el mismo FX, por lo que un FX corrupto anula todos los límites (solo el buying power del preflight frena).
- **Causa raíz**: Validación de procedencia sin validación de valor.
- **Impacto técnico**: Fallo de modo común en todos los límites EUR.
- **Impacto financiero**: Sobredimensionamiento masivo ante un artefacto corrupto (improbable pero sin barrera).
- **Impacto operativo**: Bajo.
- **Evidencia interna**: T07.
- **Evidencia externa**: https://www.ecb.europa.eu (no consultado en esta sesión)
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T07)
- **Solución propuesta**: Añadir max_age, banda y tope USD (p. ej. 60 USD/símbolo, 190 USD bruto) en sizing y OMS.
- **Alternativas**: Doble fuente FX.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: —
- **Criterios de aceptación**: FX fuera de banda o > N días => BLOCK FX_INVALID.
- **Test de regresión**: Tests parametrizados de FX extremo.

### QIE-AUD-610 — Kill switch y pérdidas dependen de un fichero en un runtime root configurable; sin anclaje, sin backup y sin procedimiento de reanudación de la pausa

- **Experto**: E06
- **Categoría**: Kill switch / recuperación
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: T06
- **Ubicación**: qie-paper/runtime.py:29-48; qie-paper/operator_cli.py:239-268,322-339; qie-paper/risk_ledger.py:132-137,178-181
- **Fragmento**:

```
root = environment.get("LOCALAPPDATA")
return os.path.join(root, "QIE", "runtime")
...
risk_module.connect(os.path.join(root, "risk.sqlite3"))
```
- **Esperado**: Kill switch irreversible frente a reinicios y cambios de ruta; estado de riesgo con copia de seguridad y cabeza anclada; procedimiento documentado de 'pausa y revisión'.
- **Real**: --runtime-root distinto o borrar risk.sqlite3 crea un ledger limpio (kill=False, pérdidas 0). DRAWDOWN_PAUSE no tiene salida salvo editar el ledger.
- **Causa raíz**: Estado de seguridad local sin anclaje.
- **Impacto técnico**: Elusión trivial (accidental o deliberada).
- **Impacto financiero**: Reanudación tras fallo podría ocurrir sin memoria de pérdidas.
- **Impacto operativo**: Riesgo de operar tras pausa sin revisión.
- **Evidencia interna**: T06.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T06)
- **Solución propuesta**: Ruta fija + marcador de génesis en el OMS/readiness; preflight exige que el ledger contenga la cabeza esperada (anclada en artefacto de evidencia); procedimiento firmado de reanudación de pausa.
- **Alternativas**: Leer equity real del broker como control cruzado del drawdown.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: —
- **Criterios de aceptación**: Ledger nuevo con OMS no vacío => BLOCK.
- **Test de regresión**: Test de reinicio con root alternativo.

### QIE-AUD-611 — Autorizaciones auto-declaradas: execution_config(True, True), paper_program_authorized + cualquier hash, frase de permiso generada por código, owner_authorized=True fijo

- **Experto**: E06
- **Categoría**: Autorización
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: lectura + T10
- **Ubicación**: qie-paper/config.py:93-100; qie-paper/operator_cli.py:173,196-202,360; qie-paper/recommendation.py:205-207; qie-paper/oms.py:149-163
- **Fragmento**:

```
flags["owner_authorized"] = True
...
"AUTORIZO PAPER QIE %s" % prepared.card.card_hash[:12],
...
modules["config"].execution_config(True, True)
```
- **Esperado**: Autorización del propietario registrada como artefacto verificable (readiness con hash del ADR/firma) y permiso por orden introducido por un humano fuera del proceso.
- **Real**: Los booleanos de autorización son argumentos; paper_authorization_hash se acepta si es hex de 64; en dry-run el propio CLI compone la frase de permiso; el panel muestra owner_authorized=True siempre.
- **Causa raíz**: Autorización modelada como formato, no como prueba.
- **Impacto técnico**: Controles de autorización no resisten un error de cableado.
- **Impacto financiero**: Ninguno hoy (sin execute cableado).
- **Impacto operativo**: Panel engañoso (PAPER_AUTHORIZED_BLOCKED).
- **Evidencia interna**: T10; lectura.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T10)
- **Solución propuesta**: Registrar en readiness_registry un tipo OWNER_AUTH con artefacto firmado; build_card verifica que paper_authorization_hash coincide; permiso por orden leído de stdin/TTY con desafío aleatorio.
- **Alternativas**: HMAC con secreto DPAPI.
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: —
- **Criterios de aceptación**: Card con hash de autorización no registrado => NO_TRADE.
- **Test de regresión**: Test negativo de hash arbitrario.

### QIE-AUD-612 — Restricciones aprobadas vs comportamiento: '1 acción' no impuesta, 4 posiciones/80 %/sector inalcanzables o no aplicados, exposiciones fijadas a 0 en CLI, límites duplicados en ≥6 sitios

- **Experto**: E06
- **Categoría**: Coherencia de restricciones
- **Severidad**: P2
- **Estado**: confirmado
- **Confianza**: alta: tabla de confirmación + T08
- **Ubicación**: qie-paper/oms.py:199-200; qie-paper/preflight.py:195-198; qie-paper/operator_cli.py:155-160; qie-research/policy.py:77-93; qie-paper/reservations.py:87-89,102; qie-paper/recommendation.py:208-210; qie-paper/risk_ledger.py:11-15; qie-paper/runtime.py:149-159
- **Fragmento**:

```
if quantity != quantity.to_integral_value() or quantity < 1:
...
proposal.entry_price, proposal.stop_price, 0, ledger.daily_loss_minor,
ledger.weekly_loss_minor, ledger.drawdown_minor, 0, 0, 0, 0, False,
```
- **Esperado**: Cada restricción con una única fuente (policy.py) y comportamiento verificable igual a lo documentado.
- **Real**: Cantidad entera ≥1 (hasta 11 acciones a 5 USD); preflight exige 0 órdenes y 0 posiciones => máx. 1 posición (más estricto que 4) y bruto ≤25 %; sector/bruto/símbolo pasan como 0 fijos; cifras 100/200/300/600/1000/2000/5000/16000 repetidas en 6 módulos.
- **Causa raíz**: Políticas copiadas como literales.
- **Impacto técnico**: Deriva entre documentos y código.
- **Impacto financiero**: Bajo (más conservador).
- **Impacto operativo**: Confusión sobre capacidad real (máx. 50 EUR desplegados).
- **Evidencia interna**: Tabla 1 del informe; T08.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T08)
- **Solución propuesta**: Importar límites desde policy.py en todos los módulos; decidir y documentar si v1 es exactamente 1 acción (añadir check quantity == 1) o 'acciones enteras'.
- **Alternativas**: —
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: —
- **Criterios de aceptación**: grep de literales de límites fuera de policy.py = 0.
- **Test de regresión**: Test de coherencia policy vs módulos.

### QIE-AUD-613 — 200 EUR/acción entera/50 EUR/1 EUR: el riesgo de 1 EUR casi nunca liga; R real heterogéneo (0,03-0,99 EUR) y costes de 0,1-2,5 R según estrategia

- **Experto**: E06
- **Categoría**: Viabilidad / dimensionamiento
- **Severidad**: P2
- **Estado**: probable
- **Confianza**: media: rejilla calculada con sizing real (confirmado); distancias de stop y costes por estrategia son escenarios no medidos
- **Ubicación**: qie-research/sizing.py:205-245; qie-research/strategies.py:58-77,255-262,312,349
- **Fragmento**:

```
stop = (range_high + range_low) / Decimal(2)   # ORB
stop = min(low, vwap - atr / Decimal(2))       # VWAP
stop = low - atr * 0.25                         # MR
```
- **Esperado**: Límites que hagan el riesgo por operación homogéneo y los costes < 0,2 R.
- **Real**: Para stops < 2 % del precio el límite que liga es 50 EUR/símbolo: riesgo real 3-50 céntimos; los costes en R son C_bps/stop_bps (independientes del capital): VWAP/MR con stops de 8-40 bps y costes 10 bps => 0,25-1,25 R. Universo limitado a 5-≈55 USD por acción (SPY/QQQ/IWM/DIA quedan fuera).
- **Causa raíz**: Tope de nominal pequeño + acciones enteras.
- **Impacto técnico**: P&L en EUR es una suma mal ponderada; la evaluación debe hacerse en R.
- **Impacto financiero**: Ganancia esperada por operación del orden de céntimos; el experimento no es económico sino estadístico.
- **Impacto operativo**: Muestra de 300 operaciones a ≤1 posición simultánea requiere muchas sesiones.
- **Evidencia interna**: E06_universe_eligibility.py.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_universe_eligibility.py
- **Solución propuesta**: Evaluar paper en R; filtrar señales con coste estimado > 0,2 R; medir distribución empírica de stop_bps y spreads IEX por estrategia antes de certificar.
- **Alternativas**: Aumentar capital solo tras evidencia (no recomendado ahora).
- **Riesgo de la solución**: Ninguno
- **Esfuerzo**: S
- **Dependencias**: Datos de spreads IEX (E04/E05).
- **Criterios de aceptación**: Informe empírico de stop_bps, coste_bps y fracción de señales ejecutables.
- **Test de regresión**: —

### QIE-AUD-614 — Límites EUR mal escalados respecto a la muestra de certificación: con R=1 EUR el hard stop (20R) se alcanza con alta probabilidad antes de 300 operaciones incluso con expectativa positiva

- **Experto**: E06
- **Categoría**: Ruina / rachas
- **Severidad**: P2
- **Estado**: probable
- **Confianza**: media: Monte Carlo sintético (modelo declarado, 20.000 simulaciones, semilla 6)
- **Ubicación**: qie-research/policy.py:80-85; qie-paper/recommendation.py:197
- **Fragmento**:

```
max_trade_risk_minor=100, ... drawdown_pause_minor=1_000, hard_drawdown_stop_minor=2_000
(item.effective_trades >= 300, "EFFECTIVE_SAMPLE_TOO_SMALL"),
```
- **Esperado**: Límites de parada coherentes con el tamaño muestral necesario y expresados también en R.
- **Real**: R=1 EUR, N=300: P(DD≥10)=0,99 y P(DD≥20)=0,72 con E=0; con E=+0,10R P(DD≥20)=0,36. Con R=0,25 EUR (caso típico por el tope de 50 EUR) P(DD≥20)≈0 aunque E=-0,10R => los límites EUR no detectan una estrategia perdedora.
- **Causa raíz**: Límites EUR fijos sin vínculo con R.
- **Impacto técnico**: Gates contradictorios: o ruido mata estrategias válidas o los límites no protegen.
- **Impacto financiero**: —
- **Impacto operativo**: Decisiones de pausa poco informativas.
- **Evidencia interna**: E06_ruin_simulation.py.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_ruin_simulation.py
- **Solución propuesta**: Definir pausa/hard stop en R (p. ej. 10R/20R) y en EUR; usar regla secuencial (SPRT/CUSUM sobre R) para abandonar estrategias.
- **Alternativas**: —
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: E03
- **Criterios de aceptación**: Documento de calibración con P(falsa parada) y P(no detectar E<0).
- **Test de regresión**: —

### QIE-AUD-615 — Gateway de referencia: TTL 900 s, acepta SHORT, sin límites; ReservationBook confía en el texto del veredicto

- **Experto**: E06
- **Categoría**: Risk Gateway (calidad)
- **Severidad**: P3
- **Estado**: confirmado
- **Confianza**: alta: T11, T12
- **Ubicación**: trader-risk/gateway.py:134,179-186; trader-risk/reservations.py:386-387,427-432
- **Fragmento**:

```
def evaluate(snapshot, ttl_seconds=900):
...
elif side == "SHORT":
```
- **Esperado**: TTL de cotización intradía de segundos; solo LONG; límites agregados.
- **Real**: PASS_RESEARCH con cotización de 14m50s y SHORT; reserve() solo compara la cadena 'PASS_RESEARCH'.
- **Causa raíz**: Núcleo genérico heredado.
- **Impacto técnico**: Si se integra tal cual (QIE-AUD-600) no protegería.
- **Impacto financiero**: —
- **Impacto operativo**: —
- **Evidencia interna**: T11/T12.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T11,T12)
- **Solución propuesta**: TTL ≤ 5-10 s para entrada, BLOCK para SHORT, verificar GatewayDecision por hash.
- **Alternativas**: —
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: QIE-AUD-600
- **Criterios de aceptación**: Tests adversariales.
- **Test de regresión**: Tests nuevos en test_gateway.py.

### QIE-AUD-616 — Día de riesgo en UTC y check.py fail-open sin marcas de tiempo

- **Experto**: E06
- **Categoría**: Reseteo de límites / heredado
- **Severidad**: P3
- **Estado**: confirmado
- **Confianza**: alta: T14, T16
- **Ubicación**: qie-paper/risk_ledger.py:158-162; trader-risk/check.py:425-426
- **Fragmento**:

```
today = as_of.date()   # as_of en UTC
...
if price_times is None:
    return None
```
- **Esperado**: Día de sesión NY (calendario XNYS) y frescura obligatoria.
- **Real**: El stop diario 'se resetea' a las 19:00/20:00 NY (sin impacto en horario regular); check() con price_times=None trata cualquier precio como fresco.
- **Causa raíz**: Simplificación.
- **Impacto técnico**: Bajo.
- **Impacto financiero**: Bajo.
- **Impacto operativo**: Bajo.
- **Evidencia interna**: T14/T16.
- **Evidencia externa**: n/a
- **Reproducción**: python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py  (T14,T16)
- **Solución propuesta**: Usar fecha de sesión del calendario verificado; price_times obligatorio.
- **Alternativas**: —
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: —
- **Criterios de aceptación**: Tests de borde.
- **Test de regresión**: —

### QIE-AUD-617 — Universo exige 'fractionable' aunque paper v1 usa acciones enteras

- **Experto**: E06
- **Categoría**: Filtro de universo
- **Severidad**: P3
- **Estado**: confirmado
- **Confianza**: alta: lectura
- **Ubicación**: qie-research/policy.py:105,168-170; qie-paper/preflight.py:184-185
- **Fragmento**:

```
require_fractionable=True,
(item.asset.active and item.asset.tradable and item.asset.fractionable ...
```
- **Esperado**: Filtros con fundamento de riesgo.
- **Real**: Excluye instrumentos no fraccionables sin razón de riesgo para órdenes enteras.
- **Causa raíz**: Herencia del diseño fraccional.
- **Impacto técnico**: Reduce universo.
- **Impacto financiero**: —
- **Impacto operativo**: —
- **Evidencia interna**: Lectura.
- **Evidencia externa**: n/a
- **Reproducción**: —
- **Solución propuesta**: Eliminar el requisito en paper v1 (con aprobación).
- **Alternativas**: —
- **Riesgo de la solución**: Bajo
- **Esfuerzo**: S
- **Dependencias**: Decisión del propietario
- **Criterios de aceptación**: —
- **Test de regresión**: —

## 10. Pruebas ejecutadas

| Comando | Resultado | Duración |
|---|---|---|
| pytest de 14 archivos del ámbito (§1) | 144 passed, 51 subtests | 0,56 s |
| `python3 -I docs/audit/multidisciplinary/scripts/E06_risk_bypass_stress.py` | 16 pruebas: 13 confirman defectos (T01-T04, T06-T14, T16), 3 refutan (T05/T15 atomicidad correcta; T02 primero refutado por un stop >1 EUR en el propio script, corregido y confirmado) | 0,2 s |
| `python3 -I docs/audit/multidisciplinary/scripts/E06_ruin_simulation.py` | Tabla §6 | 6,6 s |
| `python3 -I docs/audit/multidisciplinary/scripts/E06_universe_eligibility.py` | Rejillas §7 | <1 s |

Resumen T01-T16: T01 gateway no invocado (CONFIRMA); T02 3,91/6,91 EUR posibles (CONFIRMA); T03 ledger sin llamadores (CONFIRMA); T04 reservas caducadas, 4 EUR acumulados (CONFIRMA); T05 concurrencia qie-paper ≤2 EUR (REFUTA defecto); T06 nuevo root reinicia kill switch (CONFIRMA); T07 FX extremo/antiguo aceptado (CONFIRMA); T08 cantidad 5 acciones (CONFIRMA); T09 risk_minor no recalculado (CONFIRMA); T10 hash de autorización arbitrario (CONFIRMA); T11 gateway SHORT + 14m50s (CONFIRMA); T12 ReservationBook confía en texto (CONFIRMA); T13 check.py PASS en LIVE (CONFIRMA); T14 check() fail-open sin timestamps (CONFIRMA); T15 SQLiteReservationStore atómico (REFUTA defecto); T16 día UTC (CONFIRMA).

## 11. Investigación externa

La sesión no permitió leer contenido web: WebSearch devolvió solo títulos/URL y WebFetch respondió "límite de uso alcanzado". No atribuyo ninguna afirmación a fuentes que no he leído. Fuentes identificadas para verificar (nivel A/D, **no accedidas**): documentación de órdenes de Alpaca (`https://docs.alpaca.markets/us/docs/orders-at-alpaca`, `https://docs.alpaca.markets/us/reference/postorder.md`) y el hilo del foro de Alpaca sobre la TIF de las piernas bracket (`https://forum.alpaca.markets/t/bracket-limit-order-time-in-force-applies-to-tp-and-sl-orders-too/7334`). El hallazgo QIE-AUD-602 no depende de ellas: con piernas "day" o persistentes, la posición queda overnight porque no hay cierre. Ver `_work/sources-E06.json`.

## 12. Respuestas explícitas al perfil CRO

- **¿Gateway obligatorio, determinista, fail-closed?** Determinista sí; fail-closed en su alcance con defectos; obligatorio **no** (QIE-AUD-600).
- **¿Caminos alternativos?** Sí: el heredado trader-broker/MCP (QIE-AUD-604) y la propia composición paper, que no usa el gateway. `cancel-unfilled` y `recover` no incrementan exposición.
- **¿Pueden las pérdidas superar el riesgo presupuestado?** Sí, por diseño de los límites (QIE-AUD-603), por la ejecución stop-market y los gaps (QIE-AUD-605) y por overnight (QIE-AUD-602). Pérdida máxima teórica por posición: 50 EUR.
- **¿200 EUR / 1 acción / 50 EUR / 1 EUR compatibles?** Prudentes para seguridad e incompatibles con dos de las tres estrategias por coste en R; el límite de 1 EUR no liga; el universo se limita a 5-≈55 USD (QIE-AUD-613).
- **Riesgo de ruina**: con R=1 EUR los límites EUR paran estrategias buenas; con el R real los límites EUR no paran estrategias malas (QIE-AUD-614).

## 13. Recomendaciones

| Elemento | Recomendación |
|---|---|
| Integrar `gateway.evaluate` en `prepare()` con cotización del stream y límites agregados | ADD (bloqueante) |
| Liquidación fills→PnL EUR→`record_settlement`; no realizadas en el estado | ADD (bloqueante) |
| Supervisor de cierre intradía y cancelación de la entrada al expirar | ADD (bloqueante) |
| Sizing con presupuestos restantes (diario/semanal/DD/hard) y buffer de costes/gap | IMPROVE |
| Reservas ligadas al ciclo de vida de la posición; un solo almacén conforme al contrato | IMPROVE/REPLACE |
| Bandas y edad máxima de FX + tope absoluto USD | ADD |
| Kill switch anclado, disparo automático en PROTECTION_ERROR/UNKNOWN, procedimiento de reanudación de pausa | IMPROVE |
| Autorización del propietario como artefacto verificable | IMPROVE |
| Módulos heredados trader-broker/budget/risk (check.py) | REMOVE del árbol QIE o BLOCK (paper:false ⇒ BLOCK) |
| Límites centralizados en policy.py | IMPROVE |
| 50 EUR/símbolo, long-only, sin margen, 1 posición en v1, live prohibido | KEEP |
| Riesgo de 1 EUR por operación | KEEP como techo, pero medir en R; añadir límites en R |
| Requisito fractionable en paper v1 | INVESTIGATE (eliminar con aprobación) |
| Estrategias VWAP/reversión con stops de 8-40 pb | INVESTIGATE (coste en R) antes de certificar |

## 14. Incertidumbres residuales

- Comportamiento exacto de Alpaca con piernas bracket TIF day y con buying power en cuentas paper: no verificado (sin acceso web).
- Distancias de stop y costes por estrategia de §7: supuestos, no mediciones; deben medirse con datos IEX (A7).
- El modelo Monte Carlo es sintético (payoff fijo 1,5R, cola uniforme); las cifras son órdenes de magnitud.
- No se auditaron `bracket_reconciliation.py`, `trade_updates.py` ni `ecb_fx.py` en su totalidad (otros expertos).
- La severidad P0 de QIE-AUD-600 se basa en la integridad del control y bloquea la promoción; la exposición actual es nula porque no hay ejecución cableada.
