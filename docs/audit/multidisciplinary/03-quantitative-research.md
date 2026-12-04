# 03 — Investigación cuantitativa y estrategias (Experto 01, Head of Quantitative Research)

Baseline: `main` @ `0c8ad5b9` (2026-12-03). Rango de IDs: QIE-AUD-100 a 114. Fragmentos: `_work/*-E01.*`.

## 1. Veredicto

**QIE no tiene hoy ninguna ventaja cuantitativa demostrada, y el pipeline de investigación no está en condiciones de demostrarla ni de refutarla.** Las tres estrategias MVP (ORB Long, VWAP Pullback Long, Mean Reversion Long) son implementaciones deterministas y bien trazadas de reglas de trading discrecional. La literatura revisada solo respalda débilmente una de ellas (ORB), y en una forma distinta de la implementada. El defecto más grave no está en las reglas, sino en cómo se evalúan: **el replay cierra toda operación cuando expira la señal (10-15 min), mientras que el paper mantiene una bracket `day` sin salida temporal** (QIE-AUD-100, P0). Cualquier resultado de certificación que produzca el pipeline actual mediría una estrategia distinta de la que se operaría. A esto se suman el descarte silencioso de las señales no ejecutadas (101), una prueba de estabilidad paramétrica que se supera por construcción (102), unos costes subestimados para acciones de 5 a 50 USD con 1 acción entera (103), un detector de régimen que bajo ruido puro produce etiquetas de tendencia (104), features con nombres engañosos (105) y un universo incompatible con la restricción de 1 acción y 50 EUR por símbolo (106).

Recomendación global: **mantener todas las estrategias en BLOCK para cualquier uso operativo; corregir 100-103 y 106 antes de generar resultados con datos reales; reducir la investigación a una hipótesis principal bien especificada (ORB long en *stocks in play*, adaptada) y una de control.**

Nota de la dimensión «Ventaja cuantitativa y estrategias»: **2/10** (ver §10).

## 2. Alcance y método

- Lectura íntegra, línea a línea: `qie-research/strategies.py` (384), `features.py` (241), `regime.py` (264), `universe.py` (128), `quant_orchestrator.py` (133); los contratos `mvp-strategies-v1`, `feature-engine-v1`, `regime-baseline-v1`, `quant-orchestrator-v1` y el ADR-0003; los tests `test_qie_strategies/features/regime/universe/quant_orchestrator`.
- Lectura necesaria fuera de la partición, porque determina cómo se consumen las señales: `replay_pipeline.py` (289, íntegro), `backtest.py` (390, íntegro), `sizing.py:130-250`, `operator_cli.py:200-240,400-480`, `qie-paper/oms.py:195-271` y `tests/test_qie_replay_pipeline.py`.
- Heredados: `trader-scanner/scan.py` (docstring, setups diarios y ORB: 1-139, 480-741), `trader-entry/entry.py` (1-80, 397-564) y `trader-exit/exit.py` (1-75, 270-336, 469-484). No se revisaron red, CLI ni calendarios de esos módulos.
- Scripts aislados en `docs/audit/multidisciplinary/scripts/E01_*.py`. Importan el código del repo con `importlib` sin modificarlo y usan datos sintéticos o el fixture `tests/fixtures/trader-scanner/wall5m-2026-10-19.json.gz`. No se tocó ningún holdout ni se usaron credenciales o red desde la shell.
- Investigación externa con WebSearch/WebFetch (§8, `_work/sources-E01.json`).

## 3. Cobertura

Partición primaria: 100 % de las líneas. Secundaria: parcial y dirigida (ver `_work/coverage-E01.json`). No ejecuté la suite completa (el baseline del coordinador es suficiente). Limitación principal: **no hay datos reales de Alpaca en el repositorio**, así que ninguna afirmación sobre expectativa real es medible. Los resultados sobre el fixture corresponden a un solo día y a un tape consolidado de Yahoo, no a IEX.

## 4. Reconstrucción matemática

Notación: barras de 5 minutos b_i = (O_i, H_i, L_i, C_i, V_i), i = 0 en la apertura. La decisión se toma en `available_at` de la última barra (fin + 1 s). Señal LONG con (entry, stop, target).

### 4.1 Cadena real (replay_pipeline)

Para cada (símbolo, sesión) y cada barra k a partir de 3 (ORB) o 20 (VWAP/MR):
1. Ventana W = últimas 4 barras (ORB) o 21 (VWAP/MR). Features con `compute_opening_features` (4) o `compute_core_features` (21).
2. Régimen con observación: retorno del símbolo = C_k / C_{k-|W|+1} − 1 (sobre W), retorno del benchmark sobre la misma ventana, `distance_sma20_bps`, `realized_vol20_bps`, `relative_volume20` de W, y liquidez estática (`UniverseMetric`) más catalizador aportado por JSON.
3. Compatibilidad: ORB ∈ {UPWARD_TREND, COMPRESSION}; VWAP ∈ {UPWARD_TREND}; MR ∈ {SIDEWAYS}. UNCERTAIN, INSUFFICIENT_LIQUIDITY, EXTREME_VOLATILITY o catalizador UNKNOWN → UNKNOWN → NO_TRADE.
4. Primer CANDIDATE de la sesión → fin del bucle. Por sesión se conserva solo el candidato más temprano de todo el universo (desempate alfabético).
5. Backtest: `TradePlan(decision_at, expires_at = decision + expiry, stop, target, riesgo 1 USD, nocional 50 USD, entry_limit = entry)`, costes `CostModel(0, 1, 2, 0.03, 0)` bps, latencia 1 s, sin fracciones.
6. Entrada en la apertura de la primera barra con inicio ≥ decisión + 1 s, apertura ≤ límite y fin ≤ expiry. **En la práctica, la barra t+2**, porque t+1 empieza 1 s antes del umbral.
7. Salida: stop (prioridad STOP_FIRST, al peor entre stop y apertura), target, o **cierre de la última barra completa antes de `expires_at`**. Solo se guardan los resultados COMPLETED.

### 4.2 ORB_LONG_V1

- Rango de apertura: RH = max(H_0..H_2), RL = min(L_0..L_2) (15 min).
- Condiciones en k ≥ 3: C_k > RH y C_{k−1} ≤ RH. RV = V_k / mean(V_{k−3..k−1}) ≥ 1,0. Régimen sobre las 4 últimas barras: UPWARD_TREND (dist. SMA4 ≥ 20 bps, retorno de 3 intervalos ≥ 30 bps, benchmark > −30 bps) o COMPRESSION (σ de 3 retornos ≤ 8 bps y |dist| < 20).
- entry = C_k; stop = (RH + RL)/2; R = entry − stop; target = entry + 1,5R; expiración de 15 min.
- Ineficiencia pretendida: continuación tras ruptura del rango inicial, atribuida a la llegada de información o al desequilibrio de flujo de apertura (*stocks in play*).
- Hipótesis declarada frente a código: el código no exige ventana horaria (una ruptura a las 15:50 vale), no tiene suelo de riesgo y, con el replay, no deja que la operación llegue al target (QIE-AUD-100). Respecto a la evidencia publicada (Zarattini, Barbon y Aziz, 2024), difiere en la duración del rango (5 frente a 15 min), el stop (~% de ATR frente al punto medio), la salida (EOD frente a 1,5R / 10 min) y la selección (top-20 por volumen relativo de la apertura frente a 14 días, dentro de un universo amplio, frente a ≤25 símbolos ordenados por volumen en dólares).
- Qué la invalida: rupturas sin volumen anormal; días sin catalizador; acciones muy líquidas y eficientes; costes por tick en acciones baratas; ausencia de cola derecha (la estrategia publicada depende de pocos grandes ganadores, que el horizonte de 10 min y el target de 1,5R eliminan).
- Costes: con un riesgo mediano de 118 bps (fixture, 16 candidatos), el modelo actual cuesta ≈0,03-0,13R. Para acciones de 5-15 USD con 1 acción, el tick de 0,01 USD y las tasas redondeadas al céntimo llevan el coste a ≈0,25-0,7R (`E01_orb_fixture_scan.py`).

### 4.3 VWAP_PULLBACK_LONG_V1

- VWAP de sesión = Σ((H+L+C)/3 · V) / ΣV desde la apertura. ATR = media de los 14 últimos *true ranges* intradía.
- Condiciones (k ≥ 20, es decir, a partir de las 11:15 ET): régimen UPWARD_TREND sobre 21 barras; RV = V_k / mean(V_{k−20..k−1}) ≥ 0,75; L_k ≤ VWAP < C_k.
- entry = C_k; stop = min(L_k, VWAP − ATR/2); target = entry + 1,5R; expiración de 10 min. **Tenencia efectiva: 1 barra.**
- Ineficiencia pretendida: «compra del retroceso» en tendencia intradía, con el VWAP como soporte. No encontré literatura revisada que lo respalde como fuente de alfa. El VWAP es un benchmark de ejecución. La única referencia de práctica (Zarattini y Aziz, 2023, VWAP en QQQ) es un working paper de una firma comercial, sobre un índice y con una regla distinta (posición según el lado del VWAP).
- RV frente a las 20 barras previas: con un perfil de volumen en U, al mediodía la media previa incluye la apertura, lo que penaliza de forma sistemática el gate (QIE-AUD-105).
- La invalidan los cambios de régimen intradía, las «tendencias» que en realidad son ruido (QIE-AUD-104: 15-37 % de UPWARD_TREND bajo paseo aleatorio) y los costes. Arrastre de costes bajo el modelo actual: 0,15R de media (sintético).

### 4.4 MEAN_REVERSION_LONG_V1

- Condiciones: régimen SIDEWAYS (|dist. SMA20| < 20 bps y |retorno de 20 barras| < 30 bps); C_k < VWAP; C_k > O_k; desviación = (VWAP/C_k − 1)·10⁴ ≥ 20 bps.
- entry = C_k; stop = L_k − 0,25·ATR; target = VWAP; expiración de 15 min.
- Geometría: el beneficio potencial es ≥20 bps (a menudo cerca de ese mínimo) y el riesgo = C − L + 0,25 ATR. Con 6 bps de coste del modelo, el coste ya es el 30 % del beneficio mínimo. Con tick y tasas reales en acciones de 10-20 USD, el beneficio bruto mínimo (0,02-0,04 USD) queda cerca del coste de ida y vuelta.
- Ineficiencia pretendida: reversión intradía al VWAP. La literatura atribuye la reversión de muy corto plazo al rebote bid-ask y a desequilibrios de liquidez de menos de 1 hora, y los beneficios contrarian son menores que los costes probables (Avramov, Chordia y Goyal, 2006; Heston, Korajczyk y Sadka, 2010). Además, SIDEWAYS es casi inexistente en valores volátiles (2-8 % con σ ≥ 25 bps/barra).
- En el sintético, el 21 % de las señales MR acaban en PLAN_INVALID: la apertura de t+2 ya ha cruzado el VWAP (objetivo) o el stop.

### 4.5 Estrategias heredadas (fuera del pipeline QIE)

- `trader-scanner` diario (cierres diarios de Yahoo): breakout_20d (C > max de los 20 cierres anteriores), bull_flag (subida >10 % en 10 sesiones y rango del 5 % en las 5 últimas), reclaim_ma20, oversold (RSI14 < 30) y oversold_bounce. Son swing/diarias e incompatibles con el horizonte intradía sin overnight. Ninguna está validada.
- `trader-scanner` ORB y `trader-entry` ORB: rango de 15 min, disparo con el primer cierre > RH, `min_volume_x` opcional frente al volumen medio del rango, entradas entre 09:45 y 15:30. `trader-exit`: stop en el punto medio o el mínimo del rango, `pct`, `atr:K`; target 2R por defecto; `flat_by` 15:55; riesgo mínimo del 0,05 % del precio.
- Ningún módulo `qie-*` las importa (QIE-AUD-113). Conviene rescatar `flat_by` y el riesgo mínimo.

## 5. Features, régimen, universo y orquestador

- **Features core (21 barras):** retorno 1 barra; distancia a SMA20; σ poblacional de 20 retornos; ATR14 (TR de los índices 7-20); distancia a un VWAP móvil de 20 barras (no el de sesión); RV de la última barra frente a la media de las 20 anteriores. Son correctas aritméticamente. El ATR y el VWAP móvil no se consumen en el régimen.
- **Features «opening» (4 barras):** reutilizan los mismos nombres con otra fórmula (SMA4, σ de 3 retornos, media H−L, RV frente a 3 barras). Además, el pipeline las calcula sobre una ventana móvil, no sobre la apertura (QIE-AUD-105).
- **Redundancia:** `distance_sma20` y `symbol_return_20` están muy correlacionadas (ambas miden el desplazamiento reciente). El régimen exige las dos, por lo que en la práctica son una sola dimensión, más la volatilidad. Las estrategias recalculan su propio VWAP y ATR, sin reutilizar el vector de features más allá de la RV.
- **Correlación entre estrategias:** ORB y VWAP comparten el gate UPWARD_TREND y la dirección (long en subidas recientes), así que su correlación esperada es positiva. MR es casi disjunta por régimen. El pipeline selecciona como máximo un candidato por estrategia y sesión, sin coordinación entre familias.
- **Régimen:** los umbrales en bps son absolutos y no están escalados por la volatilidad. Bajo un paseo aleatorio sin deriva (`E01_regime_vol.py`), con σ = 6 bps/barra se obtiene un 81 % de COMPRESSION; con σ = 15, un 23 % de UPWARD_TREND y un 22 % de SIDEWAYS; con σ = 40, un 34 % de UPWARD_TREND y un 4 % de SIDEWAYS. La etiqueta es sobre todo una función de σ y genera falsos positivos de tendencia. La ablación que exige el propio contrato está pendiente.
- **Universo:** `universe.select` aplica los filtros del ADR-0003, pero (a) no se usa en el pipeline, (b) no tiene precio máximo y (c) ordena por volumen en dólares, lo que prioriza megacaps inoperables con 1 acción bajo el tope de 50 EUR. En el fixture, 14 de 16 candidatos ORB costaban más de 50 USD (QIE-AUD-106).
- **Orquestador:** cumple lo que promete el contrato (walk-forward, registro, holdout una sola vez tras desarrollo limpio). Su validez depende por completo de que la serie de entrada sea correcta, que hoy no lo es (100-102). La evaluación estadística en detalle corresponde a E03.

## 6. Pruebas ejecutadas

| Script | Comando | Duración | Resultado principal |
|---|---|---|---|
| `E01_replay_horizon.py` | `python3 -I docs/audit/multidisciplinary/scripts/E01_replay_horizon.py` | 0,3 s | Señal ORB: decisión 14:50:01, entrada 14:55:00 (t+2), salida EXPIRED 15:05 tras 2 barras, net R = 0,315. El mismo plan sin límite temporal llega al TARGET con 1,629R. Los vecinos 1,4R/1,6R dan un R idéntico (0,315). En el escenario *runaway*: 0 outcomes y 0 no_trade (la señal desaparece). |
| `E01_orb_fixture_scan.py` | idem | 1,2 s | 230 símbolos, 47 rupturas del RH a las 10:25 y 16 CANDIDATE. Bloqueos: 9 por RV, 11 por régimen UNKNOWN y 10 por INCOMPATIBLE (SIDEWAYS). RV mediana en la ruptura: 0,89. La barra 0 concentra el 23,5 % del volumen hasta las 10:25. Riesgo de los candidatos: 47-196 bps (mediana 118). Solo 2 de 16 cuestan ≤ 50 USD. Coste realista de 0,28R en CLSK (8,76 USD) frente a 0,044R del modelo. |
| `E01_synthetic_pipeline.py 60 7` | idem | 4 min 29 s | Paseo aleatorio, 4 símbolos de 12-38 USD, 60 sesiones. Candidatos base: ORB 96, VWAP 87 y MR 95 de 240 sesiones-símbolo. Barras mantenidas: 1,81 (ORB), 1,00 (VWAP), 1,67 (MR). Targets alcanzados (todas las especificaciones): 0/111 ORB, 0/81 VWAP, 3/70 MR. Sin operación (NO_ENTRY/PLAN_INVALID): 42/153, 66/147 y 75/145. Arrastre medio de costes del modelo: 0,11, 0,15 y 0,29R. Media neta base bajo el nulo: −0,26, −0,30 y +0,01 (con n de 22-37 no es informativa). |
| `E01_regime_vol.py` | idem | 26 s | Distribución de regímenes según σ (§5). |

Prueba de *look-ahead*: no detecté uso de la barra en formación. `_validate_context` exige `available_at ≤ decision`; el benchmark filtra por `available_at`; la entrada se simula ≥5 min después de la decisión, lo que es conservador pero distorsiona (QIE-AUD-112). El riesgo de información futura está en las entradas externas: `UniverseMetric` es estático por símbolo y el catalizador lo aporta el operador (QIE-AUD-106 y 108).

## 7. Hallazgos

El formato completo está en `_work/findings-E01.json`. Resumen:

| ID | Sev. | Estado | Título | Ubicación |
|---|---|---|---|---|
| QIE-AUD-100 | **P0** | confirmado | El replay cierra al expirar la señal (holding ≤ 10 min) mientras el paper mantiene una bracket `day`: se certifica otra estrategia | replay_pipeline.py:199-209; backtest.py:315-377; oms.py:230-244 |
| QIE-AUD-101 | P1 | confirmado | Las señales no ejecutadas se descartan en silencio (ni outcome ni NO_TRADE); selección adversa | replay_pipeline.py:181-215 |
| QIE-AUD-102 | P1 | confirmado | Estabilidad paramétrica vacía: los vecinos solo cambian target_r, que nunca se alcanza | replay_pipeline.py:256-265 |
| QIE-AUD-103 | P1 | confirmado | Costes fijos de ≈6 bps, sin tick, sin spread medido y sin redondeo de tasas con 1 acción | replay_pipeline.py:207; backtest.py:280-296 |
| QIE-AUD-104 | P1 | confirmado | Régimen con umbrales absolutos: tendencias falsas bajo ruido; es un proxy de σ | regime.py:82-93,184-206 |
| QIE-AUD-105 | P1 | confirmado | Features con el mismo nombre y distinta definición; RV sesgada por la U intradía | features.py:135-204; replay_pipeline.py:113-142 |
| QIE-AUD-106 | P1 | confirmado | Universo sin precio máximo, ordenado hacia megacaps y desconectado del pipeline | universe.py:76-128; replay_pipeline.py:161-164,227 |
| QIE-AUD-107 | P1 | probable | Ninguna estrategia tiene ventaja económica demostrada en la forma implementada | strategies.py:58-356 |
| QIE-AUD-108 | P2 | confirmado | Gate de catalizador inerte e inverificable | regime.py:249-254; replay_pipeline.py:123-125 |
| QIE-AUD-109 | P2 | confirmado | ORB sin ventana horaria ni suelo de riesgo; VWAP/MR ciegos hasta las 11:15 | strategies.py:220-267 |
| QIE-AUD-110 | P2 | confirmado | ≤1 operación por estrategia y día: n_eff 300 exige ≥1,7-2 años | replay_pipeline.py:187-191 |
| QIE-AUD-111 | P2 | confirmado | El sizing del replay (1 USD de riesgo, 50 USD de nocional, n acciones) difiere del paper v1 | replay_pipeline.py:199-209 |
| QIE-AUD-112 | P2 | confirmado | La entrada se salta la barra t+1 y solo mira la apertura | backtest.py:311-321 |
| QIE-AUD-113 | P2 | confirmado | Lógica heredada duplicada y divergente fuera de QIE | scan.py, entry.py, exit.py |
| QIE-AUD-114 | P3 | confirmado | Variable `opened` reutilizada en MR | strategies.py:323-342 |

Detalle del P0 (QIE-AUD-100):
- **Esperado:** el backtest simula la operación que se ejecutará.
- **Real:** `expires_at`, que es la validez de la señal, actúa como horizonte de tenencia. Con disponibilidad = fin + 1 s, la entrada cae en t+2 y la salida al cierre de t+3 (ORB/MR) o de t+2 (VWAP). En paper (`oms.py`), la bracket `time_in_force: day` mantiene stop y target sin cierre temporal, y en `qie-paper` no existe ningún mecanismo de *flatten*.
- **Corrección:** separar `entry_valid_until` de `flat_by` en el contrato de señal y versionar las estrategias como v2. Es una nueva hipótesis, sin reutilizar el holdout.
- **Criterio de aceptación:** la simulación del flujo paper y el backtest coinciden para la misma señal.

## 8. Investigación externa

| Nivel | Fuente | Afirmación respaldada | Limitaciones |
|---|---|---|---|
| A | Alpaca, *Regulatory Fees* (docs.alpaca.markets/docs/regulatory-fees, consultado 2026-12-03, página modificada 2026-11-24) | Las tasas se redondean hacia arriba al céntimo; el TAF solo se cobra en ventas; el CAT en compras y ventas | La página no da tarifas vigentes (remite a alpaca.markets/disclosures, no consultado). El importe exacto por orden con 1 acción no está verificado. |
| B | Gao, Han, Li y Zhou (2018), *Market intraday momentum*, JFE 129(2):394-414 | El retorno de la primera media hora del SPY predice el de la última media hora (1993-2013), con más fuerza en días volátiles o con noticias | Muestra anterior a 2014; no he verificado la persistencia posterior. El SPY cuesta >50 USD (haría falta un ETF barato equivalente). |
| B | Heston, Korajczyk y Sadka (2010), JF 65(4):1369-1407 | Continuación en intervalos de media hora múltiplos del día; la reversión de muy corto plazo se debe a desequilibrios de liquidez (<1 h) y al rebote bid-ask | Transversal y con universo amplio: poco compatible con ≤25 símbolos. |
| B | Avramov, Chordia y Goyal (2006), JF 61(5):2365-2394 | Las reversiones de corto plazo se concentran en valores ilíquidos y sus beneficios son menores que los costes probables | Horizonte semanal/mensual, no intradía. |
| B | McLean y Pontiff (2016), JF 71(1):5-32 (cifras vía resumen del CFA Institute) | 97 predictores: −26 pp fuera de muestra y −58 pp tras la publicación | Anomalías transversales mensuales; la cifra se tomó de un resumen secundario. |
| B/C | Zarattini, Barbon y Aziz (2024), *A Profitable Day Trading Strategy For The U.S. Equity Market*, working paper (abarbon.com, rev. 2024-05-28) | ORB de 5 min limitado a *stocks in play*: >1.600 % neto 2016-2023 frente al 198 % del S&P 500 | No revisado por pares; coautores vinculados a firmas comerciales; universo de >7.000 acciones; costes no detallados en la página. |
| C | QuantConnect, *Opening Range Breakout for Stocks in Play* (research 18444) | Reglas: top-20 por RV de los primeros 5 min frente a 14 días, precio > 5 USD, ATR > 0,50 USD, stop en múltiplo del ATR, salida EOD. La replicación de 2016 da Sharpe 2,4 | Solo 2016; los comentarios (nivel D) reportan peor desempeño en otros periodos y dependencia de pocos ganadores. |
| C | Zarattini y Aziz (2023), *VWAP: The Holy Grail for Day Trading Systems* (concretumgroup.com) | Long/short según el lado del VWAP en QQQ, 2018-2023, Sharpe 2,1 | Página comercial, no revisada por pares, con cortos e índice: no respalda el VWAP pullback long en acciones. |
| B | Chague, De-Losso y Giovannetti (2019), *Day Trading for a Living?*, WP FEA-USP | El 97 % de los day traders individuales brasileños (2013-2015) perdió dinero; sin evidencia de aprendizaje | Futuros brasileños, no acciones de EE. UU. |

Discrepancias: los working papers de firmas comerciales sobre ORB y VWAP reportan rendimientos muy altos, mientras que la literatura revisada sobre reversión y la evidencia sobre day traders minoristas apuntan a una ventaja escasa tras costes. Doy más peso a la segunda y trato las cifras de ORB como hipótesis que replicar, no como evidencia.

**Alternativas compatibles** (sin añadir por añadir):
1. **ORB long en *stocks in play*** como hipótesis principal, sustituyendo la ORB actual. RV de los primeros 5 min frente a 14 días a la misma hora, stop ≈ 10 % del ATR diario, salida EOD, solo largos, universo filtrado a 5-55 USD. Limitaciones: exige escanear un universo amplio con datos gratuitos (IEX solo ve una fracción del volumen, ver E05) y choca con el tope de ≤25 símbolos, que tendría que ser ≤25 **por día** tras el escaneo.
2. **Intraday momentum de mercado** como control: long en la última media hora de un ETF de índice de bajo precio si la primera media hora es positiva. Pocas operaciones y bajo coste de datos. Limitación: el precio unitario de los ETF de índice frente al tope de 50 EUR, y un posible decaimiento posterior a 2013.
3. VWAP pullback y MR: **no** recomiendo sustituirlas por otras reversiones intradía, porque la evidencia indica que los costes las absorben.

## 9. Respuestas a las preguntas del perfil

- **Fundamento económico:** solo ORB tiene un mecanismo plausible (atención y flujo anormales en *stocks in play*), y la implementación lo pierde (sin selección por RV transversal, sin EOD, con holding de 10 min). VWAP pullback y MR no lo tienen.
- **Ventaja estadística esperada:** desconocida. Bajo los costes realistas del segmento de 5-50 USD con 1 acción, la ventaja bruta necesaria es de ≥0,15-0,3R por operación solo para cubrir costes.
- **Generación de señales:** determinista, *point-in-time* y bien trazada (hashes). Es correcta respecto al contrato, pero el contrato no especifica el horizonte (QIE-AUD-100).
- **Indicadores y umbrales:** arbitrarios y no escalados (régimen); RV mal definida; nombres engañosos.
- **Redundancia y correlación:** dist. SMA20 ≈ retorno de 20 barras. ORB y VWAP comparten el gate y la dirección.
- **Dependencia de parámetros:** no medida. La prueba de vecinos es vacía (102).
- **Decaimiento del alfa:** cabe esperar un decaimiento sustancial de cualquier anomalía publicada (−58 pp tras la publicación de media).
- **Frecuencia de oportunidades:** en el sintético, ≈0,4 candidatos por sesión-símbolo y estrategia, pero el pipeline toma ≤1 por día. Con un fill del 60-72 %, el n_eff de 300 requiere ≥1,7-2 años de datos por estrategia. En el fixture real, solo 2 de 16 candidatos eran operables por precio.
- **Falsos positivos y negativos:** el régimen etiqueta tendencias en ruido (FP). El gate de RV intradía rechaza rupturas tempranas con volumen alto en términos absolutos (FN). El límite a precio de cierre pierde los ganadores que escapan (FN con selección adversa).
- **Compatibilidad estrategia-universo-horizonte:** mala. El universo ordenado por volumen en dólares (megacaps) es incompatible con 1 acción; MR exige baja volatilidad y el universo barato es volátil; el horizonte real (10 min) no se corresponde con los objetivos.
- **Clasificación:**
  - ORB Long: **MEJORAR/SUSTITUIR** por ORB en *stocks in play* v2 (INVESTIGATE, BLOCK operativo).
  - VWAP Pullback Long: **BLOCK** (mantener desactivada; candidata a eliminación si la ablación no muestra valor).
  - Mean Reversion Long: **REMOVE** del lote MVP (costes ≥ beneficio mínimo).
  - Heredadas diarias: **BLOCK/REMOVE** del camino QIE.
  - ORB heredado: **REMOVE** tras migrar `flat_by` y el riesgo mínimo.
  - Detector de régimen: **INVESTIGATE**.
  - Universo: **IMPROVE**.

## 10. Puntuación (dimensión «Ventaja cuantitativa y estrategias», peso 15 %)

**2/10.** Criterios: 0 = sin estrategias ni evidencia; 2 = estrategias trazables sin fundamento validado y con un pipeline de evaluación defectuoso; 5 = hipótesis fundamentada con backtest correcto y costes realistas, pero sin validación fuera de muestra; 8 = superación de gates OOS con costes estresados y paper coherente; 10 = ventaja persistente demostrada en paper.

Suma puntos la ingeniería de trazabilidad y abstención (determinismo, hashes, *fail-closed*). Restan: la ausencia de cualquier resultado con datos reales, el P0 de horizonte, los costes subestimados y un régimen sin valor demostrado. Cobertura de la evaluación: ≈85 % (no se pudo medir la expectativa real).

## 11. Recomendaciones (resumen; detalle en `_work/rules-E01.json`)

1. Separar la validez de la entrada del horizonte de salida; añadir `flat_by` 15:55 ET en research y paper (100).
2. Registrar todos los candidatos con su estado de ejecución y reportar el fill rate (101).
3. Vecinos sobre parámetros activos (102).
4. Costes por símbolo con un mínimo de un tick y una tasa mínima por orden; filtro de coste máximo en R (103).
5. Régimen escalado por σ, más la ablación preregistrada antes de usarlo como gate (104).
6. Renombrar y versionar las features; RV comparada a la misma franja horaria (105).
7. Universo con precio máximo derivado del límite por símbolo, conectado al pipeline y *point-in-time* (106).
8. Reducir el lote a ORB v2 más un control, con preregistro y análisis de potencia (107, 110).

## 12. Incertidumbres residuales

- Sin datos reales: no puedo afirmar el signo de la expectativa de ninguna estrategia.
- Fixture de un día, tape consolidado (Yahoo) y procedencia no verificada.
- Bajo el nulo, las medias netas son más negativas que el arrastre de costes. Lo atribuyo en parte al ruido de mechas del generador sintético; no lo trato como sesgo del simulador. E03/E04 deberían revisar las convenciones STOP_FIRST y el fill a target sin mejora por gap.
- No verifiqué la tarifa exacta de TAF/CAT/SEC vigente ni el comportamiento de una bracket `day` de Alpaca al cierre (E04/E06).
