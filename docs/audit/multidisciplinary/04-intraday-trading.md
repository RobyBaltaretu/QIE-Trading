# 04 — Auditoría operativa intradía (EXPERTO 02, trader intradía institucional)

Auditoría independiente de QIE desde el punto de vista de quien tiene que operar sus recomendaciones. Baseline: commit `0c8ad5b` (2026-12-03). IDs QIE-AUD-200 a 217. No se ha enviado ninguna orden, no se ha usado ninguna credencial y no se ha contactado con Alpaca. Solo se ha escrito en `docs/audit/multidisciplinary/` y `/tmp/qie-audit-E02/`.

## 1. Veredicto

**QIE no es operable hoy como sistema de recomendaciones intradía, y su investigación todavía no mide la operación que el paper ejecutaría.** La parte de control (gates, reservas, OMS idempotente, permisos) está bien hecha. El tramo que un trader necesita está ausente o mal definido: señal en vivo, horizonte de la operación, cierre por tiempo, contexto de catalizador, gap y RVOL, y un universo compatible con 1 acción entera.

- La replay de investigación cierra cada operación cuando caduca la señal: el ORB dura ≤ 2 barras, unos 10 minutos (QIE-AUD-200, P1, confirmado). El paper, en cambio, dejaría un bracket `day` abierto sin flat-by (QIE-AUD-201, P1, probable). Investigación y ejecución miden cosas distintas.
- No existe un generador de señales en vivo. La propuesta paper es un JSON escrito a mano y la señal caduca en 10-15 minutos (QIE-AUD-204, P1). Las recomendaciones llegarían tarde por construcción.
- El universo se ordena por volumen en dólares y no tiene precio máximo. Con el tope de 50 EUR por símbolo, solo 3 de las 41 rupturas ORB del fixture real serían ejecutables (QIE-AUD-202, P1).
- El catalizador sale de un fichero manual: `NONE` habilita las estrategias sin comprobar resultados ni noticias (QIE-AUD-203, P1).
- Los stops no son demasiado estrechos frente al ATR de 5 minutos. El stop en el punto medio del rango queda a una mediana de 1,64×ATR5. El problema es otro: con 1 acción barata, el coste de ida y vuelta consume entre un 12 % y un 24 % de R, y el riesgo realmente usado ronda 0,15 EUR, no 1 EUR (QIE-AUD-209).

Recomendación global: **BLOCK** a la promoción a paper de cualquier estrategia hasta resolver QIE-AUD-200, 201, 202, 203 y 204. Mantener los controles de seguridad como están.

## 2. Alcance, método y cobertura

**Partición primaria (lectura íntegra):**
- `trader-entry/entry.py` (967 líneas) y su SKILL.md;
- `trader-exit/exit.py` (735) y su SKILL.md;
- `trader-scanner/scan.py` (1083) y su SKILL.md;
- `trader-analyst/facts.py` (548) y su SKILL.md;
- `trader-alerts/alerts.py` (788); su SKILL.md solo por la cabecera del código;
- `qie-paper/recommendation.py` (269);
- los tests asociados (`test_entry`, `test_exit`, `test_scanner`, `test_analyst`, `test_alerts`, `test_qie_recommendation`).

**Partición secundaria (perspectiva operativa):**
- `qie-research/strategies.py`, `features.py`, `regime.py` y `universe.py`;
- `qie-paper/execution.py` y `config.py`.

**Contexto leído para entender el flujo real:**
- `qie-research/replay_pipeline.py`, `backtest.py`, `policy.py` y `sizing.py` (parcial);
- `qie-paper/oms.py:140-270`, `paper_orchestrator.py` y `operator_cli.py` (parcial);
- `docs/status/first-paper-readiness.md` (parcial).

Detalle en `_work/coverage-E02.json`.

**Método:** reconstrucción operativa del flujo «escaneo → señal → plan → recomendación → orden → gestión → salida». Después, verificación de las reglas clave con tres scripts aislados que importan el código del repo sin modificarlo:

| Script | Qué verifica | Datos |
|---|---|---|
| `scripts/E02_orb_wall_stop_vs_atr.py` | Geometría ORB (stop frente a ATR5, ticks, coste en R, factibilidad con 1 acción y 50 EUR, gap, RVOL de 4 barras) | Fixture real `tests/fixtures/trader-scanner/wall5m-2026-10-19.json.gz`: 234 gráficos Yahoo de 5 minutos, de 9:30 a 10:15 |
| `scripts/E02_strategy_timing_rules.py` | ORB tardío, reentrada, holding de la replay, Monte Carlo de caducidad, R:R de Mean Reversion | Sintéticos |
| `scripts/E02_legacy_and_universe_rules.py` | Gap-through en `level`, «triggered» sin caducidad, suelo de riesgo de exit.py, universo frente a tope por símbolo, motivos del sizing | Sintéticos |

**Pruebas ejecutadas:**
- `python3 -m pytest -q -p no:cacheprovider tests/test_entry.py tests/test_exit.py tests/test_scanner.py tests/test_analyst.py tests/test_alerts.py tests/test_qie_recommendation.py tests/test_qie_strategies.py`: **144 passed, 6 subtests, 0,71 s**.
- `E02_orb_wall_stop_vs_atr.py`: 0,19 s.
- `E02_strategy_timing_rules.py`: 3,5 s.
- `E02_legacy_and_universe_rules.py`: < 1 s.

Los resultados completos están en `/tmp/qie-audit-E02/`.

**Limitaciones:**
- El fixture real cubre una sola mañana (2026-10-19, hasta las 10:15) y no tiene salidas. **No mide rentabilidad.**
- El Monte Carlo es un paseo aleatorio sin deriva: ilustra una consecuencia de diseño, no una ventaja.
- No se ha verificado en paper el comportamiento real de las patas bracket con TIF `day`.
- El tipo EUR/USD de 1,16 es un supuesto; la conclusión no depende de él.

## 3. Reconstrucción operativa

### 3.1 Qué haría hoy un operador

Existen **dos flujos sin conexión entre sí:**

1. **Legado `trader-*`** (prompts para Claude y scripts con datos de Yahoo):
   - `scan.py daily/orb` escribe `watchlist.json`;
   - `entry.py` detecta el primer cierre por encima del rango de 15 minutos o de un nivel, con entradas solo entre 09:45 y 15:30;
   - `exit.py` fija el stop en el punto medio del rango (o en el mínimo, por precio, por porcentaje o por ATR), un objetivo de 2R y un flat-by a las 15:55;
   - `alerts.py` crea alertas de stop, objetivo y flat-by con cotizaciones retrasadas.

   Ningún módulo `qie-*` importa este flujo (comprobado con grep).

2. **QIE:**
   - la investigación (`replay_pipeline`) construye features, régimen y estrategia barra a barra y simula con `backtest.simulate_trade`;
   - el paper parte de un **JSON de propuesta escrito a mano** (`operator_cli.py:120-124`), que pasa por sizing, tarjeta, reserva, dry-run, el permiso «AUTORIZO PAPER QIE <hash>» (TTL de 300 s), un preflight de ≤ 10 s y un bracket limit `day`.
   - **No hay gestión de la posición tras el envío**, ni cierre por tiempo, ni cancelación automática al caducar la señal.

### 3.2 Las reglas de las estrategias QIE, vistas por un trader

| Estrategia | Entrada | Stop | Objetivo | TTL de la señal | Horizonte real en la replay |
|---|---|---|---|---|---|
| ORB_LONG_V1 | Primer cierre de 5 min por encima del máximo del rango de 15 min (la barra previa no puede estar ya por encima) | Punto medio del rango | 1,5R | 15 min | Entrada en la segunda barra tras la decisión; salida EXPIRED a los ~10 min |
| VWAP_PULLBACK_LONG_V1 | Low ≤ VWAP < cierre, régimen UPWARD_TREND, RVOL ≥ 0,75 | min(low, VWAP − ATR/2) | 1,5R | 10 min | ≤ 1 barra |
| MEAN_REVERSION_LONG_V1 | Cierre al menos 20 pb por debajo del VWAP, barra alcista, régimen SIDEWAYS | low − 0,25×ATR | VWAP | 15 min | ≤ 2 barras |

Notas:
- **VWAP y Mean Reversion** necesitan 21 barras, así que no pueden disparar antes de las 11:15 ET.
- **ORB:**
  - El «contexto» son las últimas 4 barras.
  - El «RVOL» es el volumen de la barra dividido por la media de las 3 anteriores.
  - El «régimen» UPWARD_TREND equivale a +30 pb en 15 minutos (QIE-AUD-211).

### 3.3 Mecánica temporal reproducida (script C)

Ruptura en la barra 09:45-09:50:
- decisión a las 09:50:01 y caducidad a las 10:05:01;
- la barra 09:50 no es elegible (`start < decisión + 1 s`), así que se entra a las 09:55 al open, con límite 20,30;
- salida **EXPIRED a las 10:05 tras 2 barras**, con +0,03 R.

Si el precio continúa al alza sin retroceder, no llega a haber entrada (**NO_ENTRY**): la orden límite solo se llena cuando el precio retrocede.

### 3.4 Monte Carlo sintético (script D; no es evidencia de ventaja)

Plan: stop a 1,64×ATR5 y objetivo de 1,5R; 400 caminos.

| Variante | TARGET | STOP | EXPIRED | NO_ENTRY | PLAN_INVALID | Barras medias |
|---|---|---|---|---|---|---|
| Caducidad de 15 min (la actual) | 10 | 87 | 161 | 117 | 25 | 1,04 |
| Mantener hasta las 15:55 | 101 | 252 | 0 | 17 | 30 | 5,29 |

Con la regla actual, la mayoría de las operaciones acaban EXPIRED y la métrica en R refleja el ruido de una o dos barras.

### 3.5 Geometría ORB en el fixture real (script del muro, 2026-10-19 a las 10:15)

**Rupturas:**
- 231 gráficos utilizables; 222 cotizan a ≥ 5 USD.
- 41 rupturas ORB (18,5 %). Barra de ruptura: índice 3: 14; 4: 8; 5: 3; 6: 1; 7: 4; 8: 11.

**Stop frente al ruido:**
- Distancia al stop OR-mid / ATR5 (p10/p50/p90): **1,19 / 1,64 / 2,18**.
- En porcentaje: 0,49 % / 0,76 % / 1,40 %.

**Factibilidad con 1 acción (tope de 50 EUR ≈ 58 USD, riesgo ≤ 1 EUR ≈ 1,16 USD):**
- solo 53 de los 222 valores cotizan por debajo del tope;
- **3 de las 41 rupturas son ejecutables** (CLSK, CPNG y DVN); 38 quedan bloqueadas por el nocional.

**Coste frente a R en esos 3 casos:**
- distancia al stop: 10-24 ticks;
- coste de ida y vuelta de 2 centavos: 0,09-0,21 R; de 4 centavos: 0,17-0,42 R;
- riesgo mediano realmente usado: **0,147 EUR**.

**Contexto:**
- gap absoluto (p50/p90/máx.): 0,52 % / 1,66 % / 4,26 %; 4 rupturas con gap > 2 %;
- «RVOL» de 4 barras de QIE: p50 0,88; **23 de 41 rupturas quedarían por debajo de 1,0** y serían rechazadas.

## 4. Respuestas explícitas a las preguntas del perfil

**¿Las recomendaciones llegan tarde?** Sí, por construcción:
- no hay runner en vivo (QIE-AUD-204);
- en la replay la entrada llega como pronto 5 minutos después del cierre de la barra de ruptura, y solo si el precio retrocede (QIE-AUD-207);
- con barras de 5 minutos, una propuesta manual, un permiso de 300 s y un TTL de 15 minutos, es improbable revisar y ejecutar un ORB a tiempo.

**¿Los stops son demasiado estrechos?**
- Frente al ATR de 5 minutos, no: el OR-mid queda a 1,2-2,2×ATR5.
- Frente al spread y al tick, para valores baratos con 1 acción, el coste de 1-2 ticks por lado es del 10-40 % de R (QIE-AUD-209).
- El suelo de exit.py (0,05 % del precio) acepta un stop de 3 ticks en una acción de 50 USD (QIE-AUD-212): ese suelo sí es demasiado laxo.
- En Mean Reversion el stop puede ser ajustado y el objetivo minúsculo, con un R:R de 0,48 (QIE-AUD-208).

**¿Las señales son redundantes?**
- En ORB, el filtro de régimen (subida en 15 minutos) y la propia ruptura miden lo mismo.
- El «RVOL» de 4 barras es un filtro arbitrario respecto a la ruptura (QIE-AUD-211).
- ORB es compatible con UPWARD_TREND y COMPRESSION; VWAP solo con UPWARD_TREND. Las dos pueden competir el mismo día sin una regla de prioridad, y la replay elige una sola operación al día en todo el universo (QIE-AUD-206).

**¿Opera sin contexto?** Sí:
- no hay gap ni cierre previo, ni ATR diario, premarket, niveles previos, calendario de resultados, detección de halts/LULD o tendencia del índice desde la apertura. El benchmark solo entra como suelo de −30 pb en las mismas 4 o 21 barras (QIE-AUD-203, 210);
- el catalizador `UNKNOWN` bloquea (bien), pero `NONE` se acepta sin evidencia.

**Earnings:** QIE no tiene ninguna fuente. `trader-analyst/facts.py` da el último 8-K 2.02 de EDGAR (útil como detector retrospectivo «hubo resultados en las últimas 24 horas»), pero no está conectado. Según la propia SKILL.md, la fecha del próximo informe no está en los datos de la SEC.

**Apertura y cierre:**
- El ORB se forma a las 09:30-09:45. Con el feed IEX, la subasta de apertura del mercado de cotización no está en el volumen de IEX: hipótesis razonable, no verificada con datos.
- Al cierre no hay flat-by en QIE (QIE-AUD-201) ni ventana de entradas (QIE-AUD-205).
- Los calendarios del legado para 2026-2027 coinciden con NYSE (verificado; se acaban en 2027).

**Caducidad de señales:**
- QIE sí tiene TTL (15, 10 y 15 minutos), pero lo usa también como horizonte de la operación (QIE-AUD-200).
- En el legado, «triggered» no caduca nunca (QIE-AUD-212).

**Cierre por tiempo:**
- En QIE es accidental (la caducidad) en investigación e inexistente en paper.
- En el legado existe (flat-by a las 15:55 y alerta), pero es manual.

**Gestión de posiciones, reentradas y sobreoperación:**
- No hay break-even, trailing ni invalidación tras el envío; el bracket es fijo.
- Se permite la reentrada tras una ruptura fallida (QIE-AUD-206).
- Los límites de pérdida diaria/semanal y de 4 posiciones sí actúan contra la sobreoperación en EUR.

**Liquidez:**
- El universo exige un volumen mediano de ≥ 20 M USD y un spread de ≤ 20 pb (razonable).
- La liquidez real para 1 acción no es el problema. El problema es que el universo resultante no es operable con el tope de precio (QIE-AUD-202).

**PDT:** FINRA sustituyó la regla PDT de 25.000 USD por estándares de margen intradía. Entrada en vigor el 4 de junio de 2026, con implantación por fases hasta el 20 de octubre de 2027 (Regulatory Notice 26-10). Para una cuenta real de efectivo con 200 EUR seguirían aplicando las restricciones de liquidación y de cuenta de efectivo, no revisadas aquí porque el trading real está prohibido. Para paper solo afecta si Alpaca simula la protección PDT: no verificado.

## 5. Qué necesitaría un trader profesional antes de confiar en una señal QIE

Una tarjeta con, como mínimo:

1. **Hora y antigüedad:** hora de la barra de decisión, latencia desde el cierre de barra, minutos restantes de TTL y si el precio sigue por encima del nivel o ya se ha invalidado.
2. **Contexto del día:**
   - gap respecto al cierre previo, en % y en ATR diario;
   - ATR diario de 14 sesiones;
   - máximo y mínimo previos;
   - RVOL respecto a la media de 14-20 días a la misma hora (con la nota de que el volumen es solo IEX);
   - tendencia de SPY/QQQ desde la apertura.
3. **Catalizador con fuente:** resultados (BMO/AMC), 8-K reciente, halt o LULD hoy, noticias.
4. **Geometría de la operación:**
   - entrada, stop y objetivo, con R en USD y EUR;
   - stop en ticks y en ATR5;
   - coste de ida y vuelta estimado en R;
   - R:R neto.
5. **Plan de salida completo:** stop, objetivo, cierre por tiempo concreto (hora), y qué hacer con un llenado parcial o sin llenado.
6. **Evidencia:**
   - número de operaciones históricas de *esa* regla, con el mismo horizonte que se va a ejecutar;
   - expectativa neta y su intervalo de confianza;
   - tasa de llenado y slippage medidos en sombra.
7. **Estado del sistema:** salud del stream, desfase del reloj y supervisor de fin de sesión activo.

Hoy la tarjeta (`recommendation.py`) solo contiene los puntos 4 (parcial) y 6 (agregado), más hashes de procedencia.

## 6. Comparación con metodologías profesionales (sin aceptar afirmaciones comerciales)

- **ORB «stocks in play».** El working paper de Zarattini, Barbon y Aziz (SFI 24-98, 2024; nivel B, no revisado por pares, con un coautor vinculado a una firma de formación) restringe el ORB a valores con actividad anormal, principalmente por noticias. La implementación pública de QuantConnect (nivel C) define:
  - RVOL = volumen de los primeros 5 minutos frente a la media de 14 días;
  - filtro ATR(14 d) > 0,50 USD;
  - órdenes stop en el máximo del rango;
  - stop basado en el ATR diario;
  - salida al cierre.

  QIE difiere en lo esencial: no selecciona stocks in play, el RVOL no es histórico, usa una orden límite al cierre de la barra (no un buy-stop) y la caducidad es de 15 minutos en lugar del cierre de sesión. Las cifras de rentabilidad del paper (Sharpe 2,81, etc.) **no se aceptan como evidencia** para QIE: son de los autores y no se han verificado.
- **Momentum intradía de mercado.** Gao, Han, Li y Zhou (JFE 2018, nivel B, solo la ficha consultada) documentan que el retorno de la primera media hora del índice predice la última. Es una hipótesis de contexto de índice, distinta del ORB por acción.
- **LULD.** Bandas del 5 % (Tier 1) y del 10 % (Tier 2) para valores de más de 3 USD, estado límite de 15 s y pausa de 5 minutos (FINRA, nivel A). Una barra ausente por pausa hace fallar la estrategia (fail-closed en investigación). En vivo no hay detección.
- **Gestión de salida institucional.** Salida programada antes del cierre, cancelación automática de órdenes vivas y supervisión de órdenes huérfanas. Alpaca documenta que los bracket solo admiten `day`/`gtc`, que no admiten horario extendido y que una orden `day` sin llenar se cancela tras la subasta de cierre (nivel A). Un informe de usuario (nivel D) indica que las patas heredan el TIF `day`.

## 7. Hallazgos

El detalle completo (los 25 campos del formato) está en `_work/findings-E02.json`. Resumen:

| ID | Sev. | Estado | Título | Ubicación principal |
|---|---|---|---|---|
| QIE-AUD-200 | P1 | confirmado | La replay cierra cada operación en la caducidad de la señal (ORB ≤ 2 barras) | backtest.py:311-321, 351-357; replay_pipeline.py:199-209 |
| QIE-AUD-201 | P1 | probable | Paper sin cierre por tiempo; bracket `day` que puede dejar la posición overnight | oms.py:232-245; execution.py:142-157 |
| QIE-AUD-202 | P1 | confirmado | Universo sin precio máximo, incompatible con 1 acción y 50 EUR (3/41 rupturas ejecutables) | universe.py:76-128 |
| QIE-AUD-203 | P1 | confirmado | Catalizador/earnings de fichero manual; `NONE` habilita sin verificar | research operator_cli.py:429-445; replay_pipeline.py:123-125 |
| QIE-AUD-204 | P1 | confirmado | Sin generador de señales en vivo; propuesta JSON manual con TTL de 10-15 min | paper operator_cli.py:103-170 |
| QIE-AUD-205 | P2 | confirmado | Sin ventana horaria: ORB a las 15:55 | strategies.py:170 |
| QIE-AUD-206 | P2 | confirmado | Reentradas sin límite; research 1/día frente a paper sin límite | strategies.py:245-254; replay_pipeline.py:181-191 |
| QIE-AUD-207 | P2 | confirmado | Entrada límite al cierre: no llena en continuación y salta una barra | backtest.py:311-321 |
| QIE-AUD-208 | P2 | confirmado | Mean Reversion con R:R < 1 (0,48) y beneficio de centavos | strategies.py:338-356 |
| QIE-AUD-209 | P2 | confirmado | Coste de ida y vuelta del 12-24 % de R; riesgo usado de 0,15 EUR | strategies.py:255-262 |
| QIE-AUD-210 | P2 | confirmado | Sin contexto de gap, premarket, niveles previos ni índice | replay_pipeline.py:100-136 |
| QIE-AUD-211 | P2 | confirmado | «RVOL» ORB = barra/3 barras previas; «régimen» con 15 minutos | features.py:194-203 |
| QIE-AUD-212 | P2 | confirmado | Legado: «triggered» sin TTL ni invalidación; ruptura `level` en gap | entry.py:508-536 |
| QIE-AUD-213 | P2 | confirmado | Dos flujos paralelos; SKILL.md admite «going live» | trader-*/SKILL.md (Safety) |
| QIE-AUD-214 | P3 | confirmado | Escáner heredado: rupturas sin caducidad ni RVOL; beta | scan.py:622-737 |
| QIE-AUD-215 | P3 | confirmado | El universo exige `fractionable` con acciones enteras | universe.py:95 |
| QIE-AUD-216 | P3 | confirmado | Sizing: motivo BELOW_MINIMUM_NOTIONAL engañoso; 4 acciones en lugar de «1» | sizing.py:226-237 |
| QIE-AUD-217 | P3 | confirmado | Tarjeta: umbrales codificados, sin TTL máximo ni gates de hora/R:R | recommendation.py:194-211 |

### Detalle de los P1

**QIE-AUD-200 — La caducidad de la señal se usa como horizonte de la operación.**
- *Esperado:* el TTL limita la entrada; la vida de la posición la rigen el stop, el objetivo, la invalidación y un exit_by explícito.
- *Real:* `simulate_trade` liquida en `expires_at` cuando hay `entry_limit`, y la pipeline siempre lo fija. Reproducido: entrada a las 09:55 y salida EXPIRED a las 10:05.
- *Impacto:* PF, IC y expectativa en R miden operaciones de 10 minutos que no son las del paper, y una certificación así no es transferible.
- *Solución:* separar `entry_expires_at` y `exit_by` en TradePlan y aplicar el mismo `exit_by` en el paper; recertificar. Esfuerzo M.
- *Test:* posición con TTL de 15 minutos que sobrevive hasta `exit_by`.

**QIE-AUD-201 — No hay flat-by en el paper.**
- *Esperado:* un supervisor que cierre a las 15:55 (12:55 en cierres anticipados) y cancele automáticamente la entrada no llenada.
- *Real:* bracket limit `day` y ningún flatten; `cancel-unfilled` es manual; `allow_overnight=False` es solo un flag.
- *Evidencia:* Alpaca (A): una orden `day` sin llenar se cancela tras la subasta de cierre. Foro (D): las patas `day` se cancelaron al día siguiente.
- *Estado:* probable. Hay que verificarlo en paper sin enviar órdenes nuevas hasta que esté autorizado.
- *Solución:* supervisor de fin de sesión idempotente con reconciliación y bloqueo de entradas si no está activo. Esfuerzo M.

**QIE-AUD-202 — Universo frente al tope por símbolo.**
- *Real:* en el ejemplo sintético, 22 de los 25 seleccionados superan los 58 USD por acción. En el fixture real solo 53 de 222 valores son operables por precio y solo 3 de 41 rupturas. El dataset AAPL/SPY no es operable con 1 acción.
- *Solución:* añadir `max_price_usd` derivado del tope y del FX, y un filtro de ATR diario compatible con el riesgo por acción; o decidir el uso de fracciones (requiere aprobación). Esfuerzo S.

**QIE-AUD-203 — Catalizador.**
- *Real:* `CatalystEvidence` sale de `--catalyst-evidence` (JSON) con cualquier hash. `NONE` habilita las estrategias y no hay ninguna fuente de resultados.
- *Solución:* contrato catalyst-evidence-v1 con fuentes; detector automático de 8-K item 2.02 en EDGAR (gratuito); tratar `NONE` sin fuentes como `UNKNOWN` en el paper. Esfuerzo M.

**QIE-AUD-204 — Sin runner en vivo.**
- *Real:* qie-paper no importa las estrategias; la propuesta es manual.
- *Solución:* un runner paper que vaya del stream a snapshot, features, régimen, estrategia y Proposal, con la misma implementación que la replay, latencia medida (p95 ≤ 20 s) y paridad de hash. Esfuerzo L.

## 8. Reglas operativas (inventario resumido; detalle en `_work/rules-E02.json`)

KEEP:
- TTL de la señal como ventana de entrada;
- no contar barras no cerradas;
- fail-closed ante barras ausentes;
- `UNKNOWN` del catalizador ⇒ NO_TRADE;
- límites de pérdida diaria y semanal y de 4 posiciones;
- liquidez mínima de 20 M USD y spread de ≤ 20 pb;
- calendarios 2026-2027 (verificados contra NYSE).

IMPROVE:
- stop OR-mid (añadir un mínimo en ticks/ATR y un coste/R máximo);
- objetivo de 1,5R (validarlo con el horizonte correcto);
- «RVOL» ORB;
- régimen ORB;
- suelo de riesgo del 0,05 % de exit.py;
- `require_fractionable`;
- motivos del sizing.

REPLACE:
- caducidad como horizonte de la operación ⇒ `exit_by`;
- entrada límite al cierre de la barra ⇒ regla de entrada explícita y modelada.

ADD:
- flat-by del paper;
- ventana horaria;
- máximo de entradas por símbolo y día;
- R:R mínimo y beneficio mínimo frente al coste;
- filtro de gap/ATR diario;
- RVOL histórico por hora del día;
- detector de resultados (8-K 2.02);
- detección de LULD/halts;
- precio máximo del universo;
- invalidación de la señal.

REMOVE/BLOCK: el flujo heredado `trader-*` como camino operativo de QIE (conservarlo solo como material educativo, alineando los textos de seguridad).

## 9. Mejoras propuestas, con su prueba

| # | Regla | Prueba de aceptación |
|---|---|---|
| 1 | `TradePlan.entry_expires_at` + `exit_by` = min(15:55 ET, cierre − 5 min) | Test de backtest: la posición sobrevive al TTL; comparación de resultados antes y después en el mismo dataset congelado (sin usar el holdout) |
| 2 | Supervisor de fin de sesión en paper | Reloj simulado: una sola orden de cierre a las 15:55 y patas canceladas; recuperación tras una caída a las 15:50 |
| 3 | Ventanas de entrada: ORB 09:50-11:30; VWAP/MR 10:30-15:00 | Ruptura a las 15:50 ⇒ NO_TRADE OUTSIDE_ENTRY_WINDOW |
| 4 | `max_entries_per_symbol_day=1` común a replay y paper | Re-ruptura ⇒ NO_TRADE; mismo número de operaciones en replay y en sombra |
| 5 | Gates MIN_RR ≥ 1,0 y objetivo − entrada ≥ 3× el coste de ida y vuelta | Caso de Mean Reversion del script ⇒ NO_TRADE |
| 6 | Stop mínimo de 8-10 ticks y ≥ 1×ATR5; coste de ida y vuelta/R ≤ 0,10 | Casos del fixture con R < 10 ticks ⇒ NO_TRADE |
| 7 | `max_price_usd` ≤ 0,9 × (tope por símbolo × FX) en el universo | Todos los símbolos del snapshot pasan `size_long` con precisión 0 |
| 8 | `gap_atr` y `rvol_tod_14d` point-in-time; gap > 1 ATR diario sin catalizador ⇒ NO_TRADE | Tests con 14 sesiones sintéticas; ablación en walk-forward |
| 9 | Catalizador: 8-K item 2.02 en las últimas 24 h ⇒ EARNINGS (bloqueo o estrategia aparte); `NONE` sin fuentes ⇒ `UNKNOWN` | Fixture EDGAR offline (`tests/fixtures/trader-analyst`) |
| 10 | Entrada: buy-stop limit en range_high + 1 tick con deslizamiento máximo, o límite con llenado intrabarra | Tasa de llenado y slippage medidos en 60 sesiones de sombra |
| 11 | Runner de señales en vivo con paridad de hash | Mismas barras ⇒ misma StrategySignal en replay y runner; latencia p95 ≤ 20 s |

## 10. Investigación externa (detalle en `_work/sources-E02.json`)

- **A** — Alpaca, *Placing Orders* (bracket: TIF `day`/`gtc`, sin horario extendido; una orden `day` se cancela tras la subasta; un stop elegido pasa a orden de mercado): https://docs.alpaca.markets/us/docs/orders-at-alpaca.md
- **A** — FINRA Regulatory Notice 26-10 (márgenes intradía que sustituyen a la regla PDT; vigor el 04-06-2026 y fases hasta el 20-10-2027): https://www.finra.org/rules-guidance/notices/26-10
- **A** — FINRA, *Guardrails for market volatility* (LULD 5 %/10 %, 15 s, pausa de 5 minutos): https://finra.org/investors/insights/guardrails-market-volatility
- **A** — NYSE, *Hours & calendars* (festivos y cierres anticipados de 2026-2027 que coinciden con el código): https://www.nyse.com/markets/hours-calendars
- **B** — Zarattini, Barbon y Aziz (2024), SFI RP 24-98: https://ideas.repec.org/p/chf/rpseri/rp2498.html
- **B** — Gao, Han, Li y Zhou (2018), JFE 129(2) 394-414 (solo la ficha): https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414
- **C** — QuantConnect, *Opening Range Breakout for Stocks in Play*: https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/
- **C** — Markets Media, *Outlook 2026* (IEX con un 6 % de la cuota de bolsas, sin contar el OTC): https://www.marketsmedia.com/outlook-2026-bryan-harkins-iex-group/
- **D** — Foro de Alpaca, patas bracket con TIF `day`: https://forum.alpaca.markets/t/bracket-limit-order-time-in-force-applies-to-tp-and-sl-orders-too/7334
- La página de Alpaca *Working with /orders* no responde la pregunta sobre las patas (consultada, sin contenido útil).

**Discrepancias:** la documentación oficial de Alpaca no dice si las patas heredan el TIF. Solo hay un informe de usuario (D). Por eso QIE-AUD-201 queda como «probable».

## 11. Incertidumbres residuales

- El comportamiento real de las patas bracket `day` en Alpaca paper.
- La magnitud real del no-llenado y del slippage de la entrada límite.
- La representatividad de un solo día en el fixture.
- La subasta de apertura y el volumen IEX en las primeras barras.
- El efecto de corregir el horizonte (QIE-AUD-200) sobre la rentabilidad. Puede mejorar o empeorar: **no se ha estimado** para no usar ningún holdout oficial.
- La existencia de una ventaja real en cualquiera de las tres estrategias, que esta auditoría no ha evaluado (corresponde a E01/E03).
