# 05 — Validación estadística y Model Risk (Experto 03)

Baseline: commit `0c8ad5b` (2026-12-03). Rango de IDs QIE-AUD-300…314. Fragmentos: `_work/findings-E03.json`, `coverage-E03.json`, `sources-E03.json`, `rules-E03.json`, `score-E03.json`, `summary-E03.md`; resultados crudos en `_work/results-E03/`; scripts en `scripts/E03_*.py`.

## 1. Veredicto

**La maquinaria de evidencia es conservadora frente a falsos positivos, pero no está calibrada como test estadístico y, tal como está diseñada, es prácticamente incapaz de certificar una ventaja intradía realista.** Además, el simulador de entrada limit infla los resultados en una magnitud parecida a las ventajas que se buscan. A día de hoy QIE no tiene **ninguna** evidencia estadística de ventaja: no existe ningún resultado sobre datos reales en el repositorio. Todo lo que hay son tests sintéticos de mecánica.

- Error tipo I (control negativo): 0 de 2.000 experimentos de una estrategia aleatoria pasan la certificación, aunque se probaron 20 variantes por dataset para simular data snooping. **El control de falsos positivos funciona, pero por la conjunción de folds, no por el alpha 0,0025 declarado.**
- Potencia (control positivo): con una ventaja neta conocida de **+0,20 R por operación**, la aceptación es del **0 %** con 640, 1.015 y 1.520 sesiones. Con +0,40 R/op. y la distribución binaria la aceptación pasa de 27 % a 0 % y 0 % al **añadir datos**. Es una propiedad perversa: más evidencia produce menos certificaciones.
- Simulación: STOP_FIRST, el gap a través del stop, la latencia y el point-in-time son correctos. En cambio, el fill limit solo en apertura (+0,07–0,11 R/op. espurios en paseo aleatorio), la abstención ante un gap bajo el stop y el uso de la expiración de la señal como time-stop hacen que lo simulado no sea lo que se ejecutaría.

Nota de **Rigor estadístico: 3/10** (cobertura ≈90 %).

## 2. Alcance y método

Leí línea a línea backtest, bootstrap, certification, validation, quant_metrics, experiment_registry, replay_pipeline, point_in_time, policy, code_provenance, artifact_io, timemachine, strategies, sizing, quant_orchestrator y los 6 contratos. Las partes relevantes de operator_cli y features las leí parcialmente. Los tests de la partición los revisé por muestreo de funciones y fixtures. No lancé la suite completa (baseline del coordinador). Las pruebas importan los módulos reales con `importlib` (igual que `tests/_load.py`), usan datos sintéticos y registros SQLite en memoria, y no modifican nada del repositorio.

**Limitación:** no ejecuté `replay_pipeline.generate` de extremo a extremo sobre varios años. Habría exigido fabricar un `FrozenDataset` Alpaca sintético multi-símbolo, con un coste aproximado de 4,5 ms por trade más el cálculo de contexto en cada barra. En su lugar sustituí las estrategias por entradas aleatorias sobre el **backtest real** (réplica en float verificada: 1.500 comparaciones contra `simulate_trade`, 0 discrepancias) y pasé los resultados por la cadena real `quant_orchestrator.run` → `validation` → `quant_metrics` → `bootstrap` → `certification` → `experiment_registry`.

## 3. Reconstrucción matemática

**Backtest (`simulate_trade`).** La decisión se toma en `available_at` de la barra de señal (fin de barra + retraso). La entrada es la primera barra con `start ≥ decisión + latencia (1 s)`, así que se salta la barra en curso y se entra a la apertura de la barra *siguiente a la siguiente*. Con límite (todas las estrategias usan `entry_price = close` de la barra de señal) solo se llena si `open ≤ límite`, al precio `open`. El tamaño se calcula como `q = floor(min((B−2F)/(E−S+c₁−2F), N/E))`, con B = 1 USD, N = 50 USD y acciones enteras.

Salida barra a barra:
- `low ≤ stop` → `min(stop, open)` (stop primero; el gap se llena a la apertura, que es peor);
- si no, `high ≥ target` → `target` (aunque el open esté por encima: conservador);
- vencimiento → cierre.

Costes: `(E+X)·q·(com+half-spread+slip)/1e4 + X·q·reg/1e4 + 2F`. En el pipeline son 0 / 1 / 2 / 0,03 bps, es decir, ≈6 bps ida y vuelta. Fórmula de R: `R = (gross − costes)/((E−S)·q + costes_en_stop)`.

**Bootstrap.** Es un moving-block no circular sobre la secuencia de operaciones (una por sesión). Usa bloque L = 5, 5.000 remuestreos, semilla 19 y valores con −0,05 R restado antes de remuestrear. El IC es percentil 95 % bilateral (2,5 % por cola).

**Walk-forward.** Hay 126 sesiones finales de holdout. Los folds tienen la forma train 252 (expanding) / purge 5 / validation 63 / embargo 5 / test 63, con paso 63, y los tests resultan contiguos. **Solo se evalúa `fold.test`.** Para F folds hacen falta `325 + 63F + 126` sesiones.

**Métricas por fold (`build_fold_evidence`).**
- n = número de sesiones con operación (≥30, o el fold "falta");
- expectativa = media − 0,05;
- IC del bootstrap;
- PF y DD sin estrés;
- `cost_stress_pass = ci_lower > 0`;
- estabilidad = los dos vecinos con media > 0 y dispersión ≤ 0,25 R.

**Certificación.** Cada fold y el holdout deben cumplir: expectativa > 0, IC inferior > 0, PF ≥ 1,3, DD ≤ 10 R, stress y estabilidad. Además se exige Σn ≥ 300, `adjusted_alpha ≤ 0,0025` y exactamente una evaluación del holdout. El holdout solo se abre si todos los folds pasan.

**Alcanzabilidad de n = 300 (universo ≤ 25, una operación por sesión y estrategia, folds de 63):**

| Operaciones/sesión f | Folds F necesarios | Sesiones totales | Años aprox. |
|---|---|---|---|
| 1,0 | 3 | 640 | 2,5 |
| 0,6 | 6 | 829 | 3,3 |
| < 0,476 | — | inalcanzable (fold < 30 casos → INSUFFICIENT) | — |

El tamaño del universo no ayuda: el pipeline elige una sola operación por sesión, aunque haya 25 símbolos.

## 4. Pruebas ejecutadas

| Prueba | Comando | Semillas / tamaño | Resultado | Duración |
|---|---|---|---|---|
| (a) Control negativo, sin costes | `python3 scripts/E03_negative_control.py --seeds 0:100 --costs zero --out /tmp/qie-audit-E03/neg_zero_640.json` | 100 datasets × 20 variantes = 2.000 experimentos, 640 sesiones, semillas numpy 10000–10099 | **0 % PASS**, 0 % holdout abierto, 100 % REJECT. Media de R +0,020; mejor variante por dataset +0,089 R de media (snooping + sesgos de simulación). Por fold: IC>0 1,35 %, PF≥1,3 23 %, DD≤10R 94 %, estabilidad 51 % | 206 s |
| (a) Smoke con costes del pipeline | `... --seeds 0:2 --costs pipeline` | 40 experimentos | 0 % PASS; media −0,090 R; mejor variante −0,049 R | 5 s |
| (b) Control positivo | `python3 scripts/E03_positive_control.py --seeds 15 --out /tmp/qie-audit-E03/pos.json` | 15 semillas/celda × 63 celdas = 945 runs | ver tabla siguiente | 193 s |
| (c) Intrabarra, gaps y fills | `python3 scripts/E03_intrabar.py --out /tmp/qie-audit-E03/intrabar.json` | 9 casos a mano + 20.000 trayectorias (semilla 7) + 3×20.000 pareadas (semilla 11) | ver §4.2 | 2 s |

El primer lanzamiento en segundo plano (300 semillas) se interrumpió al reiniciarse el entorno. Los tamaños indicados son los efectivamente ejecutados.

### 4.1 Control positivo: tasa de QUANT_GATE_PASS

Ventaja μ = R neto conocido por operación. "Binaria": +1,5 / −1 (sd ≈ 1,22). "Mixta": salidas por tiempo incluidas (sd ≈ 0,85).

| μ | Binaria f=1 (640 / 1015 / 1520) | Binaria f=0,6 (640 / 1015 / 1520) | Mixta f=1 (640 / 1015 / 1520) |
|---|---|---|---|
| 0,00–0,20 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| 0,30 | 0,07 / 0 / 0 | 0 / 0 / 0 | 0,13 / 0,13 / 0 |
| 0,40 | 0,27 / 0 / 0 | 0 / 0 / 0 | 0,80 / 0,60 / 0,33 |

Causa dominante de rechazo: `CONFIDENCE_INTERVAL_NOT_POSITIVE` en al menos un fold, seguida de PF y DD. Con 15 semillas por celda el error estándar de cada proporción llega a ≈±0,13. Las conclusiones cualitativas (≈0 hasta +0,2 R; potencia decreciente con L) son robustas a ese tamaño.

### 4.2 Intrabarra y gaps (`backtest.simulate_trade` real)

| Caso | Resultado | Valoración |
|---|---|---|
| Señal al cierre de la barra 14:30 | entrada a la apertura de las 14:40 (se salta la barra 14:35) | sin look-ahead; conservador |
| Stop y objetivo en la misma vela | STOP, −1,00 R | correcto (conservador) |
| Gap a través del stop | salida a la apertura 19,2, −1,60 R | correcto |
| Gap a través del objetivo | salida a 21,0 (objetivo), no al open 21,6 | conservador |
| Gap bajo el stop antes de entrar | **ABSTAIN PLAN_INVALID**: perdedor eliminado | QIE-AUD-307 |
| Límite tocado intrabarra | **NO_ENTRY** | QIE-AUD-306 |
| Límite atravesado y siguiente open 19,80 | **fill a 19,80 < límite 20,00 (+0,67 R)** | QIE-AUD-306 |
| Expiración de 10 min con límite | se sale tras 1 barra (EXPIRED) | QIE-AUD-308 |
| Expiración sin límite | sale al cierre de la barra 14:45–14:50, pero registra `exit_at` 14:45 | QIE-AUD-308 |

Comparación pareada en paseo aleatorio, sin costes, entre el modelo y una orden limit en reposo (benchmark estilizado):

| φ (AR(1) por minuto) | Fill del modelo | R medio por operación, modelo | R medio, orden en reposo | Diferencia pareada |
|---|---|---|---|---|
| 0 | 61,6 % | +0,086 | +0,012 | +0,37 R |
| −0,15 | 62,4 % | +0,047 | +0,008 | +0,31 R |
| +0,15 | 60,5 % | +0,128 | +0,018 | +0,45 R |

El 6,7 % de los fills del modelo abrían bajo el stop y se eliminan.

## 5. Hallazgos

El detalle completo, con los 25 campos, está en `_work/findings-E03.json`. Resumen:

| ID | Sev. | Estado | Título | Ubicación |
|---|---|---|---|---|
| QIE-AUD-300 | P1 | confirmado | El alpha 0,0025 es declarativo; el IC usado es 95 % por fold; `hypothesis_index` no se acota a 20 | certification.py:189-194; bootstrap.py:61,185 |
| QIE-AUD-302 | P1 | confirmado | El stress de costes ≡ IC>0 (duplicado), solo −0,05 R; PF/DD sin estrés | quant_metrics.py:113-118 |
| QIE-AUD-303 | P1 | confirmado | El holdout "único" es por `experiment_id`; holdout posicional y reutilizable; `negative_results_recorded` = True fijo | experiment_registry.py:119-126; validation.py:125; quant_orchestrator.py:97 |
| QIE-AUD-305 | P1 | confirmado | La conjunción de gates por fold con n ≤ 63 da potencia ~0 y decreciente con los datos | certification.py:157-253 |
| QIE-AUD-306 | P1 | confirmado | El fill limit solo en apertura, al precio de apertura: sesgo optimista | backtest.py:315-326 |
| QIE-AUD-308 | P1 | probable | La expiración de la señal hace de time-stop; el cierre de la salida es posterior a `exit_at`; probable divergencia con el bracket de paper | backtest.py:350-377 |
| QIE-AUD-301 | P2 | confirmado | `effective_trades` es un recuento bruto | quant_metrics.py:112-115 |
| QIE-AUD-304 | P2 | confirmado | El walk-forward no usa train/validation; 325 sesiones desperdiciadas | quant_orchestrator.py:79-83 |
| QIE-AUD-307 | P2 | confirmado | Un gap bajo el stop antes de entrar elimina el perdedor | backtest.py:327-328 |
| QIE-AUD-309 | P2 | confirmado | MBB no circular, bloque fijo y percentil sin calibrar | bootstrap.py:175-187 |
| QIE-AUD-310 | P2 | confirmado | Estabilidad paramétrica trivial (target ±0,1 R) | replay_pipeline.py:256-265 |
| QIE-AUD-311 | P2 | confirmado | El sizing de 1 USD / 50 USD con acciones enteras descarta operaciones sin contarlas | replay_pipeline.py:199-215 |
| QIE-AUD-312 | P2 | hipótesis | Supervivencia: métricas de universo estáticas suministradas por el operador | replay_pipeline.py:15-20,161 |
| QIE-AUD-313 | P2 | confirmado | Time Machine heredado: i.i.d., sin costes, entrada en la barra de señal, veredicto sugestivo | timemachine.py:349-490,631-662 |
| QIE-AUD-314 | P3 | confirmado | "Overall PASS" con la mejor de 3 estrategias; fixtures de 80 operaciones por fold, imposibles en la realidad | operator_cli.py:556; test_qie_certification.py |

No encontré look-ahead en features, régimen, benchmark, selección de candidatos ni bootstrap. Todos usan `available_at ≤ decisión`, y el bootstrap valida `available_at ≤ as_of`.

## 6. Evaluación de los gates

| Gate | Coherente | Alcanzable | Juicio |
|---|---|---|---|
| Alpha 0,0025 | No: no se aplica | — | Decorativo; sustituir por DSR / SPA / Holm sobre todos los ensayos registrados |
| n ≥ 300 | Sí como recuento | Sí, con 2,5–3,3 años y f ≥ 0,6 | No es un n efectivo; dimensionar por potencia |
| PF ≥ 1,3 | Redundante con la expectativa | Muy ruidoso con n ≤ 63 | Aplicar sobre la muestra agregada |
| DD ≤ 10 R | Arbitrario | Falla con frecuencia en distribuciones de sd alta | Comparar con la distribución bootstrap del DD |
| Expectativa > 0 | Sí | Sí | KEEP |
| IC > 0 en cada fold | La conjunción es excesiva | Potencia ≈0 con +0,2 R | Sustituir por un IC agregado HAC o stationary bootstrap |
| Walk-forward | Plantilla sin ajuste | — | Usar todo el pre-holdout como OOS, o CSCV |
| Holdout único | Solo por ID | — | Registro global por fechas |
| Estabilidad paramétrica | Trivial | Casi automático | Rejilla amplia + PBO |
| Stress de costes | Duplicado | — | Re-simulación con costes ×2–×3 en bps |
| 60 sesiones paper | — | — | Con ≤60 operaciones, el SE de la media ≈ 0,16 R (sd 1,2): no puede validar rentabilidad, solo implementación (fill rate, slippage, divergencia con el backtest) |

**Conclusión:** en conjunto los gates son **demasiado restrictivos por diseño** (potencia) y **demasiado permisivos en gobernanza** (holdout reutilizable, alpha no aplicado, fill optimista). Si se relaja la conjunción sin corregir 303 y 306, el riesgo de falsos positivos subiría de forma significativa.

## 7. Correctitud: distinciones pedidas

- **Correctitud matemática.** Las fórmulas de coste, R, PF, DD y cuantiles son correctas. El bootstrap percentil es un estimador válido pero sin calibrar. El "Bonferroni" no se implementa como test.
- **Correctitud de implementación.** El código es determinista y fail-closed. Los defectos son de modelo (306, 307, 308), no bugs aritméticos.
- **Evidencia estadística.** No existe: no hay ningún resultado sobre datos reales en el repositorio.
- **Rentabilidad simulada.** No hay ninguna. Los resultados de este informe son sintéticos y no deben citarse como rentabilidad.
- **Rentabilidad observada.** Ninguna. Paper no ha operado según el código revisado.
- **Rentabilidad futura.** Desconocida. No doy tasas de acierto.

## 8. Respuestas a las preguntas del encargo

**¿Puede una estrategia sin ventaja pasar la certificación?** En las pruebas, no: 0/2.000, incluso con 20 variantes por dataset. Pero hay dos matices:
1. Con costes cero, la mejor variante aleatoria muestra +0,089 R de media, por data snooping más sesgos de fill.
2. El control descansa en la conjunción y no en el alpha. Si se reutiliza el holdout entre experimentos (303), el error real no está acotado.

**¿Puede rechazar sistemáticamente estrategias válidas?** Sí. Rechazó el 100 % de las estrategias con +0,20 R/op. incluso con 6 años de datos.

**Riesgo de resultados positivos falsos (pregunta 17).** Hoy el riesgo principal no es que la certificación los acepte, sino que:
- el simulador infle la expectativa (306): unos +0,07–0,11 R, del orden de las ventajas plausibles;
- el holdout se itere (303);
- el horizonte simulado no sea el que se opera (308).

## 9. Recomendaciones (KEEP / IMPROVE / …)

Detalle en `_work/rules-E03.json`.

- **KEEP:** STOP_FIRST, gap del stop al open, latencia y entrada posterior a la señal, point-in-time, hash-chain del registro, expectativa neta > 0.
- **REPLACE:**
  - la conjunción de IC/PF por fold, por un test agregado OOS con t ≥ 3 o DSR, y chequeos de "ningún fold significativamente negativo";
  - el alpha decorativo, por DSR / SPA / Holm con N real de ensayos;
  - el stress de costes, por una re-simulación;
  - el modelo de fill limit, por un fill al tocar el límite;
  - la expiración como time-stop, alineándola con paper.
- **IMPROVE:**
  - n efectivo con varianza de largo plazo;
  - stationary bootstrap circular con bloque Politis-White;
  - registro global de periodos de holdout;
  - estabilidad sobre una rejilla amplia + PBO;
  - contar las abstenciones.
- **ADD:**
  - controles negativo y positivo (estos scripts) como tests lentos de regresión de la certificación;
  - análisis de potencia previo para fijar el tamaño de datos;
  - benchmark trivial (entrada aleatoria con el mismo horizonte) contra el que comparar cada estrategia.
- **Hoja de ruta mínima:**
  1. Corregir 306, 307 y 308.
  2. Rediseñar los gates (300, 302, 305) y validarlos con estos controles: error tipo I ≤ nominal y potencia ≥ 80 % con +0,2 R.
  3. Congelar ≥ 2,5 años de datos IEX y ejecutar una sola vez.

## 10. Investigación externa

Detalle en `_work/sources-E03.json`.

**Limitación importante:** WebFetch devolvió un error de límite de uso. Solo pude obtener los resultados del buscador (título y URL), así que **el contenido no se leyó en esta sesión**. Las afirmaciones que siguen proceden del conocimiento general de la literatura y deben verificarse.

- Bailey & López de Prado, Deflated Sharpe Ratio (SSRN 2460551), nivel B.
- Bailey, Borwein, López de Prado & Zhu, PBO/CSCV (SSRN 2326253; J. Computational Finance), nivel B.
- Harvey, Liu & Zhu, "...and the Cross-Section of Expected Returns" (NBER w20592; RFS 2016), nivel B.
- White (2000), Reality Check (Econometrica 68(5)), nivel B.
- Hansen (2005), SPA (JBES), nivel B.
- Politis & White (2004), con la corrección de Patton, Politis & White (2009), longitud de bloque, nivel B.
- Politis (2003), revisión del bootstrap en series temporales, que cubre Politis & Romano (1994), nivel B.

No hubo contradicciones relevantes entre fuentes.

## 11. Incertidumbres residuales

- Los costes y spreads reales de IEX están sin medir (corresponden a E04).
- La equivalencia de órdenes con paper (308) es solo probable.
- La cobertura del bootstrap bajo AR(1) no se midió directamente.
- El control positivo usa 15 semillas por celda.
- El pipeline real de estrategias no se ejecutó sobre años de datos.
- El benchmark de "orden en reposo" es estilizado: el límite igual al último precio llena siempre.
