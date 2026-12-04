# 09 — Arquitectura de software y calidad de código (Experto 07)

- Experto: E07 — Arquitecto principal de software financiero
- Baseline: `main` @ `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7` (clon superficial, árbol limpio)
- Hallazgos: QIE-AUD-700 … QIE-AUD-715 (`_work/findings-E07.json`, fuente canónica con todos los campos)
- Scripts: `scripts/E07_structure.py`, `scripts/E07_repro.py`, `scripts/E07_perf.py` (artefactos en `/tmp/qie-audit-E07/`)
- Borrador complementario: `02-real-architecture.md`

## 1. Veredicto

**QIE está bien construido a nivel de componente y mal integrado a nivel de sistema.** Los módulos `qie-*` son pequeños (≤ 740 líneas), puros, con validación de entrada estricta, `Decimal`, hashes canónicos, transacciones `BEGIN IMMEDIATE` en casi todos los ledgers y una cobertura de tests unitaria alta. Pero:

1. **La cadena de valor no está conectada** (QIE-AUD-700, P1). Features → régimen → estrategia solo existen offline dentro de `replay_pipeline`; no hay motor de decisión sobre datos vivos, la propuesta paper es un JSON escrito a mano, `paper_orchestrator.execute()` no tiene punto de entrada y el registro de rendimiento paper no recibe datos.
2. **La integridad de la evidencia y los controles operativos tienen defectos reproducibles**: carrera que rompe para siempre la cadena hash del registro de readiness (QIE-AUD-701, P1, 5/5 ensayos); el kill switch del CLI queda bloqueado mientras la consola está abierta (QIE-AUD-702, P1); la certificación acepta resultados de un JSON editable sin re-derivarlos del dataset (QIE-AUD-709, P1).
3. **El código heredado no se ha retirado**: el repo sigue publicándose como plugin `day-trader-skill` con un ejecutor de órdenes vía Alpaca MCP fuera de todos los controles QIE (QIE-AUD-705, P1), y ~1.175 líneas de `trader-risk` (gateway + reservas) son código huérfano que duplica `qie-paper/reservations.py` (QIE-AUD-706).

Sí hay **sobreingeniería localizada** (hash-chains en 6 almacenes, 9+ ficheros SQLite, re-validación y re-hash en cada paso del replay, 4 ADR + 19 contratos para un sistema que aún no emite una recomendación viva) y, a la vez, **infraingeniería en lo esencial** (falta el componente que compone el flujo, configuración única de política y una unidad de trabajo transaccional). Nota de la dimensión “Arquitectura y calidad de código”: **4,5 / 10** (ver §10).

## 2. Alcance y método

- Lectura íntegra línea a línea de la partición primaria: `qie-paper/{runtime, paper_orchestrator, research_supervisor, operator_cli, process_lock, performance, paper_observation}.py`, `qie-research/{operator_cli, artifact_io, code_provenance, dataset_store}.py`, `.claude-plugin/*`, `requirements-paper.txt`, `.gitignore`, `tests/_load.py`, ADR-0001 (secciones de decisión y modos). Lectura completa adicional (por trazabilidad del flujo): `qie-paper/{reservations, execution, readiness_registry, recovery}.py`, `qie-research/replay_pipeline.py`, partes de `alpaca_dataset.py`, `availability_store.py`, `stream_health.py`, `observability.py`, cabeceras de `trader-risk/{gateway,reservations}.py`, `trader-broker/ticket.py` y `SKILL.md`, `README.md` (cabecera).
- Transversal estructural (AST, sin ejecutar el código auditado) sobre los **77 ficheros Python productivos (22.500 líneas, 959 funciones)**: complejidad McCabe, grafo de inyección `modules["x"]`, puntos de entrada, manejadores amplios, funciones sin llamador, helpers duplicados, referencias desde tests (`E07_structure.py`).
- Reproducciones aisladas (`E07_repro.py`, R1–R5) y benchmarks sintéticos (`E07_perf.py`, cProfile, escalado de memoria).
- Tests de la partición: no re-ejecutados individualmente (baseline del coordinador: 589 passed / 2 failed, ambos en `test_repo.py`); las pruebas propias se ejecutaron con datos sintéticos.
- No se ha hecho investigación web en esta sesión por limitación de tiempo/uso; la comparación con frameworks (§9) se basa en conocimiento previo del auditor y se marca como **no verificada** (`sources-E07.json`, `accessed:false`).

## 3. Arquitectura real (resumen; detalle y diagramas en 02-real-architecture.md)

- **No hay paquetes Python**. Las carpetas tienen guion (`qie-paper`, `trader-risk`) y no son importables. Ningún módulo productivo importa a otro: toda la composición se hace en los dos CLI (`qie-paper/operator_cli.py:24-42`, `qie-research/operator_cli.py:226-241`), que cargan por ruta 45 y 29 módulos con `spec_from_file_location` y los pasan como un diccionario `modules` (inyección por cadena de texto). Los tests repiten el patrón (`tests/_load.py`).
- **Puntos de entrada**: 2 CLI QIE + 11 CLI heredados `trader-*` + 3 PS1 (`start-local`, `stop-local`, `install-autostart`). El proceso de larga vida es `operator_cli.py dashboard`, que arranca 3 hilos daemon (observación paper, histórico de gráficos, supervisor de investigación → `stream_service`) y un servidor HTTP de solo GET.
- **Persistencia**: ≥9 ficheros SQLite independientes en `%LOCALAPPDATA%\QIE\runtime|evidence` (oms, reservations, risk, audit, performance, readiness, stream-health, experiments, availability-observations) + artefactos JSON content-addressed + ficheros de estado JSON. Sin transacción común.
- **Módulos no alcanzables desde ningún punto de entrada QIE**: `qie-research/universe.py`, `qie-paper/readiness.py`, todo `trader-risk/gateway.py` y `trader-risk/reservations.py`; funciones sin llamador productivo: `performance.record_recommendation/record_outcome`, `risk_ledger.record_settlement`, `reservations.release`, `point_in_time.select_universe`, `strategies.validate_signal`, `market_clock.market_phase/require_regular_session`, `stream_supervisor.heartbeat_check/disconnected`, `paper_orchestrator.execute` (lista completa en `/tmp/qie-audit-E07/structure.txt`).

## 4. Métricas estructurales

| Ámbito | Ficheros | Líneas | Funciones | CC media | CC>10 | CC>20 |
|---|---|---|---|---|---|---|
| qie-research | 29 | 6.090 | 210 | 8,30 | 52 | 20 |
| qie-paper | 35 | 6.556 | 286 | 6,37 | 44 | 15 |
| trader-* (heredado) | 13 | 9.854 | 463 | 7,14 | 93 | 29 |

Funciones más complejas: `trader-risk/check.py:377 check` (CC 224, 372 líneas), `trader-entry/entry.py:408 evaluate` (70), `qie-research/operator_cli.py:174 main` (67, 412 líneas: un único `if/elif` de 9 comandos), `qie-paper/dashboard.py:86 handler` (62) y `_route_get` (57), `qie-research/certification.py:175 evaluate_strategy` (43), `qie-paper/oms.py:375 _project` (42).

Duplicación de utilidades (misma función reimplementada): `_utc` en 30 módulos, `_hash` 19, `_is_hash`/`_decimal` 18, `_jsonable` 12 (con variantes no idénticas, p. ej. tratamiento de `Enum` en `paper_orchestrator._jsonable` vs `artifact_io._jsonable`), `_canonical` 8; en el código heredado el cálculo manual de horario de verano (`_nth_sunday`, `eastern_offset`, `to_eastern`) aparece en 9 módulos. 48 manejadores `except Exception` (3 tragan la excepción con `pass`). 1 clase sombrea un builtin (`runtime.RuntimeError`, QIE-AUD-714).

## 5. Hallazgos

Resumen (formato completo de 25 campos en `_work/findings-E07.json`):

| ID | Sev. | Estado | Título | Ubicación principal |
|---|---|---|---|---|
| QIE-AUD-700 | P1 | confirmado | Cadena dato→señal→recomendación no conectada en vivo; propuesta paper manual; sin punto de entrada de envío; registro de rendimiento sin productor | qie-paper/operator_cli.py:120-124; paper_orchestrator.py:176-185; performance.py:136-163 |
| QIE-AUD-701 | P1 | confirmado | Carrera en `readiness_registry.record` rompe la cadena hash para siempre | qie-paper/readiness_registry.py:78-97 |
| QIE-AUD-702 | P1 | confirmado | Kill switch del CLI bloqueado mientras corre el dashboard (lock compartido) | qie-paper/operator_cli.py:328-339,389-441 |
| QIE-AUD-705 | P1 | confirmado | Plugin `day-trader-skill` + ejecutor de órdenes heredado (Alpaca MCP, live por configuración) fuera de los controles QIE | .claude-plugin/plugin.json; trader-broker/* |
| QIE-AUD-709 | P1 | confirmado | Certificación acepta outcomes de un JSON editable; code_hash del evaluador, no del generador | qie-research/operator_cli.py:474-572 |
| QIE-AUD-703 | P2 | confirmado | `ProcessLock` con carrera TOCTOU (dos titulares) | qie-paper/process_lock.py:35-60 |
| QIE-AUD-704 | P2 | confirmado | `owner_authorized=True` cableado; `preflight_ready` gate muerto; PREFLIGHT/STREAM/UNIVERSE sin escritor | qie-paper/operator_cli.py:192-215 |
| QIE-AUD-706 | P2 | confirmado | `trader-risk/gateway.py` y `reservations.py` huérfanos; dos sizing, dos reservas, dos operator_cli | trader-risk/*; qie-paper/reservations.py |
| QIE-AUD-707 | P2 | confirmado | Límites de riesgo como literales en ≥6 módulos; sector y máx. 4 posiciones no aplicados en paper | runtime.py:149-159; reservations.py:87-102; oms.py:207 … |
| QIE-AUD-708 | P2 | confirmado | Sin atomicidad entre SQLite: reserva BOUND huérfana; `release()` sin llamadores | execution.py:73-76; reservations.py:188-213 |
| QIE-AUD-710 | P2 | confirmado | Universo cableado a 5 símbolos en 2 módulos; `universe.py` sin conectar | research_supervisor.py:16; paper_observation.py:16 |
| QIE-AUD-711 | P2 | confirmado | Composición por diccionario sin contratos ni paquete; helpers duplicados | operator_cli.py (ambos); tests/_load.py |
| QIE-AUD-712 | P2 | confirmado | Replay lento (≈1 s por símbolo-sesión) y memoria ≈2,6 KB/barra; hashing/validación repetidos y revalidación O(n²) | qie-research/replay_pipeline.py; strategies.py:126 |
| QIE-AUD-713 | P3 | probable | Hilos daemon sin supervisión; excepciones silenciadas | research_supervisor.py:31-60,352-359 |
| QIE-AUD-714 | P3 | confirmado | `class RuntimeError(ValueError)` sombrea el builtin | qie-paper/runtime.py:10 |
| QIE-AUD-715 | P3 | confirmado | Comandos de lectura abren conexiones de escritura; dashboard retiene el lock global | operator_cli.py:322-389 |

No se ha identificado ningún P0 desde la óptica de arquitectura. QIE-AUD-705 podría escalar a P0 si E09 confirma que el plugin está instalado o instalable con credenciales reales.

### 5.1 Detalle de los P1

**QIE-AUD-700 — Flujo no conectado.** El grafo de inyección (02, §2) muestra que `features`, `regime`, `strategies`, `backtest` y `point_in_time` solo los usa `replay_pipeline.generate` (offline, dataset congelado de barras de 5 minutos, `alpaca_adapter.py:91`). `stream_service` (vivo, barras de 1 minuto vía WebSocket) solo escribe barras y eventos de salud. El único constructor de `Proposal` es `operator_cli.py:124`, que lee `--proposal <json>`: precio de entrada, stop, objetivo, régimen y hashes de señal/features los escribe el operador. Además, el dry-run se autoautoriza con `"AUTORIZO PAPER QIE %s" % card_hash[:12]` (`operator_cli.py:173`) —aceptable para un preview sin POST, pero confirma que el paso de autorización no está implementado como interacción. `execute()` no tiene llamador. `performance.progress()` alimenta el panel con 0 sesiones / 60 restantes porque nadie registra recomendaciones ni resultados.

**QIE-AUD-701 — Readiness.** `record()` lee la cabeza (`SELECT … ORDER BY sequence DESC LIMIT 1`) en autocommit y luego inserta dentro de `with connection:`. Con 4 procesos × 50 escrituras: 200 filas, 197 `previous_hash` distintos, `verify()` falla y `latest()` lanza en **5/5 ensayos** (R1). Los escritores reales concurrentes existen: el hilo `research_supervisor` del dashboard (FX cada 6 h, calendario, disponibilidad cada 5 min) y el CLI de investigación (`fetch-ecb-fx`, `fetch-calendar`, `availability-status --finalize`, `fetch-historical-certified`, `quant-evaluate-batch`). Es el único almacén hash-encadenado sin `BEGIN IMMEDIATE` (oms, reservations, risk, audit, performance, stream-health sí lo usan). Corrección: 5 líneas.

**QIE-AUD-702 — Kill switch.** `dashboard` toma `qie-paper.lock` durante toda su vida (`operator_cli.py:389`) y `kill-switch`, `recover` y `cancel-unfilled` exigen el mismo lock (`:330-358`). R2: `kill-switch BLOQUEADO: another QIE paper process is active`. El dashboard solo atiende GET. Hoy es latente porque no hay ruta de envío, pero es bloqueante antes de cualquier sesión paper.

**QIE-AUD-705 — Ruta paralela heredada.** `.claude-plugin/plugin.json` publica `"skills": "./"` con nombre `day-trader-skill` y autor del proyecto original; `trader-broker/SKILL.md:58-112` guía la instalación de `alpaca-mcp-server` y `ticket.py` prepara JSON para `place_stock_order`, con riesgo evaluado por `trader-risk/check.py` (reglas heredadas, no los límites de 1/2/3/6 EUR) y contempla explícitamente `LIVE ACCOUNT, REAL MONEY` si `"paper": false` (`ticket.py:369-370`, `SKILL.md:199-206`). Ningún módulo `qie-*` referencia `trader-*` ni viceversa: son dos sistemas en un mismo repo.

**QIE-AUD-709 — Certificación sin cadena de custodia.** `pipeline-generate-batch` escribe un `quant-batch` JSON; `quant-evaluate-batch` lo carga con `artifact_io.load`, que solo comprueba que el nombre del fichero coincide con su propio SHA-256 (recalculable por cualquiera), y solo compara los campos de texto `dataset_hash`/`calendar_hash` con readiness. Los `net_r` se aceptan tal cual, `pipeline_hash` no se verifica y `code_provenance.snapshot` se calcula al evaluar (y excluye `trader-*`). El resultado (`QUANT_GATE PASS`) es lo que habilita el dry-run (`qie-paper/operator_cli.py:119-133`).

## 6. Persistencia, transacciones y concurrencia

| Almacén | Fichero | Transacción de append | Cadena hash | Observación |
|---|---|---|---|---|
| OMS | oms.sqlite3 | BEGIN IMMEDIATE | sí (eventos) | correcto |
| Reservas paper | reservations.sqlite3 | BEGIN IMMEDIATE | row_hash por fila | sin `release` en uso; límites literales |
| Riesgo | risk.sqlite3 | BEGIN IMMEDIATE | sí | `record_settlement` sin llamador ⇒ pérdidas diarias/semanales nunca se alimentan |
| Auditoría | audit.sqlite3 | BEGIN IMMEDIATE | sí | correcto |
| Rendimiento paper | performance.sqlite3 | BEGIN IMMEDIATE | sí | sin productor |
| Readiness | readiness.sqlite3 | **cabeza fuera de transacción** | sí | QIE-AUD-701 |
| Stream | stream-health.sqlite3 | BEGIN IMMEDIATE | sí | correcto |
| Experimentos | experiments.sqlite3 | BEGIN IMMEDIATE | — | correcto |
| Disponibilidad | availability-observations.sqlite3 | `with connection` (INSERT único) | — | correcto (PK) |

- `journal_mode=WAL` + `synchronous=FULL` en todos: durable, adecuado a un único equipo Windows. `readiness` y `availability` no fijan `busy_timeout` (usan el `timeout=5` por defecto de `sqlite3.connect`).
- Las lecturas del panel usan conexiones `mode=ro` con snapshot (`runtime.open_read_runtime`), correcto; pero `status`/`dashboard` abren además las 5 conexiones de escritura (QIE-AUD-715).
- Hilos: 3 daemon en el dashboard + `ThreadPoolExecutor` de hasta 5 hilos para disponibilidad + heartbeat; cada hilo abre sus propias conexiones (correcto con `sqlite3` por defecto). No hay supervisión de liveness (QIE-AUD-713).
- Atomicidad entre agregados: ninguna (QIE-AUD-708, R4: reserva `BOUND` sin intent consume 100/200 de riesgo abierto hasta expirar; la tercera reserva se rechaza).
- `ProcessLock`: exclusión por convención (pid en fichero), carrera reproducida 5/10 con ventana ensanchada (QIE-AUD-703).

## 7. Rendimiento, memoria y latencia (medido)

Entorno: Python 3.13, 1 proceso, datos sintéticos (25 símbolos incl. SPY, barras de 5 min, 78 por sesión, paseo aleatorio), `E07_perf.py`.

| Medida | Resultado |
|---|---|
| `build_dataset` + `validate_dataset` | 1 día 0,06 + 0,03 s; 20 días 1,22 + 0,62 s; 60 días 4,08 + 2,13 s; 120 días 9,38 + 4,54 s (lineal) |
| Pico RSS tras construir el dataset | 20 d 110 MB; 60 d 291 MB; 120 d 645 MB (≈2,6 KB por barra; extrapolación 300 sesiones ≈1,6 GB) |
| `replay_pipeline.generate` (3 estrategias × 3 variantes) | 1 día **20,0 s**; 5 días **129 s** (≈0,8–1,1 s por símbolo-sesión) |
| Extrapolación a 300 sesiones (orden de magnitud para n_eff = 300) | ≈2 h por batch en un núcleo |
| Coste unitario | `build_market_snapshot` 543 µs; `compute_core_features` 1.064 µs (21 barras) |
| Perfil (cProfile, 1 día) | 60–70 % del tiempo en `_jsonable`/`canonical_hash` (features, point_in_time, replay) y `strategies._validate_context` (≈5 M evaluaciones/día: revalida todas las filas de la sesión en cada paso ⇒ O(n²)); las variantes vecinas recalculan features idénticas |
| Ruta paper | `reservations.reserve` 3,98 ms (fsync WAL FULL); `dashboard_state` con ledgers vacíos 0,04 ms |
| `readiness_registry.latest` | 10 eventos 0,29 ms; 100 → 2,7 ms; 1.000 → 22,4 ms (verifica toda la cadena y re-hashea cada artefacto en cada llamada; el panel la invoca ≥2 veces por refresco de 5 s) |

Conclusión: la latencia interna de la ruta paper es irrelevante frente a la red (ms). El cuello de botella es el **ciclo de investigación** (horas por batch, cientos de MB–GB), causado por re-validación y re-hash defensivos en el bucle interno, no por la escala del problema (25 símbolos caben holgadamente en memoria en formato columnar). `readiness.latest` crece linealmente y conviene limitarlo (cabeza cacheada + verificación incremental).

## 8. ¿Sobreingeniería para 25 instrumentos y 200 EUR?

Sí, en tres frentes concretos, y no en otros:

- **Sobra**: (a) cadenas hash en 6 almacenes locales de un único usuario sin adversario externo con acceso de escritura — un WAL con `synchronous=FULL` y copias de seguridad dan la misma garantía práctica; (b) 9+ ficheros SQLite para un volumen de decenas de filas/día; (c) hashing canónico y re-validación completa en cada barra del replay; (d) 4 ADR + 19 contratos + panel React + panel privado + autostart antes de tener una sola recomendación viva; (e) 7.400 líneas heredadas sin uso.
- **No sobra**: `Decimal` en dinero, validación de entrada fail-closed, OMS con estados `SUBMISSION_UNKNOWN` y reconciliación, separación research/paper, credenciales DPAPI, contenido direccionado por hash para datasets. Son proporcionados incluso a 200 EUR porque el objetivo declarado es demostrar (o descartar) una ventaja, y eso exige reproducibilidad.
- **Falta** (infraingeniería): un compositor del flujo vivo, una fuente única de política/configuración, una unidad de trabajo transaccional y un test de integración extremo a extremo.

El monolito modular (ADR-0001) es la decisión correcta para este tamaño; el problema no es el estilo arquitectónico sino que la “modularidad” se ha implementado sin paquete ni contratos tipados, y sin el módulo que une las piezas.

## 9. Comparación con proyectos de referencia (nivel C, no verificada en esta sesión)

> Basada en conocimiento previo del auditor sobre los repositorios públicos; no se consultaron las fuentes durante esta auditoría (ver `sources-E07.json`, `accessed:false`). Debe verificarse antes de usarse para decisiones.

| Proyecto | Rasgo arquitectónico relevante | Qué aporta frente a QIE | Coste/riesgo de adoptarlo |
|---|---|---|---|
| LEAN (QuantConnect) | Motor por eventos; el mismo algoritmo corre en backtest y vivo; modelos enchufables de fill, slippage, comisiones, brokerage | Paridad backtest/vivo por construcción (lo que falta en QIE-AUD-700) | C#/.NET, gran tamaño; excesivo para 25 símbolos; no recomendado migrar |
| NautilusTrader | Núcleo Rust/Cython, bus de mensajes, `Strategy` idéntica en backtest y live, adaptadores de venue | Mismo principio de paridad; OMS/risk engine maduros | Curva alta, dependencia binaria, adaptador Alpaca no garantizado; solo como referencia de diseño |
| Backtrader | Python puro, `Cerebro` + `Strategy.next()` por barra, analizadores | Patrón simple de bucle por barra con estado incremental | Mantenimiento comunitario limitado; no aporta certificación |
| vectorbt | Backtest vectorizado (NumPy/Numba) sobre matrices símbolo × tiempo | Órdenes de magnitud más rápido para barrer parámetros/variantes (cuello de botella §7) | Añade dependencias; riesgo de look-ahead si no se gestiona disponibilidad; útil solo para exploración, no para certificación |
| QuantLib | Biblioteca de valoración de derivados/curvas | Ninguno relevante (acciones/ETF intradía long-only) | Descartar |

Recomendación: **no migrar de stack**. Copiar el principio común a LEAN/Nautilus/Backtrader —una única función de estrategia invocada por el mismo bucle en replay y en vivo— dentro del código actual, y, si el tiempo de investigación se vuelve limitante, añadir una ruta vectorizada con NumPy (ya disponible en el entorno de auditoría, pero hoy no es dependencia del proyecto) solo para exploración, manteniendo la ruta exacta actual para la certificación.

## 10. Qué conservar, encapsular, reemplazar o eliminar

### 10.1 Módulos heredados `trader-*`

| Módulo | Líneas | Uso por QIE | Decisión | Motivo |
|---|---|---|---|---|
| trader-risk/gateway.py | 190 | ninguno (solo tests) | **REPLACE→integrar o REMOVE** | Controles valiosos (quote stale, spread, halt, sesión); o se invocan en `paper_orchestrator.prepare` antes de `reserve`, o se elimina |
| trader-risk/reservations.py | 985 | ninguno (solo tests) | **REMOVE** (mover a legacy/) | Duplica `qie-paper/reservations.py`; ADR-0002 obsoleto en la práctica |
| trader-risk/check.py | 862 | ninguno | **REMOVE** | CC 224 en una función; reglas heredadas incompatibles con los límites QIE |
| trader-broker/ticket.py + SKILL.md | 734 | ninguno | **REMOVE** (prioritario) | Ruta de órdenes paralela (QIE-AUD-705) |
| trader-budget/size.py | 881 | ninguno | **REMOVE** | Duplica `qie-research/sizing.py` |
| trader-entry/entry.py, trader-exit/exit.py | 967 / 735 | ninguno | **REMOVE** | Lógica de entrada/salida no certificada, datos Yahoo |
| trader-timemachine/timemachine.py | 956 | ninguno | **REMOVE** (conservar fixtures) | ADR-0001 lo descarta como núcleo |
| trader-scanner/scan.py | 1.083 | ninguno | **ENCAPSULATE** como herramienta de exploración fuera del árbol QIE, o REMOVE | Fuentes no oficiales |
| trader-news/news.py, trader-analyst/facts.py, trader-pelosi/ptr.py | 546 / 548 / 566 | ninguno | **ENCAPSULATE** (posible fuente de catalizadores para E08) o REMOVE | Solo con procedencia/disponibilidad point-in-time |
| trader-alerts/alerts.py | 788 | ninguno | **REMOVE** | Sustituido por el panel |
| .claude-plugin/*, README.md | — | — | **REPLACE** | Describir QIE; retirar el manifiesto de plugin |

### 10.2 Módulos QIE

| Módulo/área | Decisión | Nota |
|---|---|---|
| oms, execution, bracket_reconciliation, recovery, alpaca_client, preflight, snapshots, secret_store | KEEP | Núcleo sólido; consolidar persistencia (QIE-AUD-708) |
| reservations (paper) | IMPROVE | Política inyectada, exposición abierta real, sector/posiciones, `release` en el ciclo |
| readiness_registry | IMPROVE | `BEGIN IMMEDIATE`; cabeza cacheada; productores para PREFLIGHT/UNIVERSE o retirarlos |
| runtime, operator_cli (paper) | IMPROVE | Flags derivados de evidencia; lock solo para escrituras; kill switch siempre disponible |
| process_lock | REPLACE | Lock del SO |
| research_supervisor, paper_observation, chart_history | IMPROVE | Supervisión de hilos; universo desde artefacto |
| performance | KEEP (conectar) | Necesita productor |
| replay_pipeline, features, point_in_time, strategies | IMPROVE | Memoización y validación en frontera, no en el bucle; reutilizar en el runner vivo |
| operator_cli (research) | IMPROVE | Dividir `main` (CC 67); fusionar generate+evaluate o registrar el batch (QIE-AUD-709) |
| universe, readiness (paper) | IMPROVE o REMOVE | Conectar o eliminar |
| Utilidades duplicadas | REPLACE | `qie_common` (tiempo, hash canónico, decimal) |

## 11. Respuestas a las preguntas del perfil

- **¿Arquitectura correcta?** El estilo (monolito modular, local, stdlib) es adecuado. La implementación carece del componente de composición y de paquete/contratos.
- **Modularidad / acoplamiento / cohesión**: cohesión alta por módulo; acoplamiento bajo en código pero oculto en claves de texto `modules[...]` y en literales de política duplicados.
- **Duplicación y código muerto**: alta (≈44 % del Python productivo es heredado sin uso; 30 copias de `_utc`).
- **Funcionalidades incompletas**: flujo vivo, envío, registro de resultados, universo, preflight registrado, liquidaciones del risk ledger.
- **Validación de esquemas**: exhaustiva y manual (comparación de `set(keys)`, `_is_hash`), sin un mecanismo común; correcta pero costosa (§7).
- **Manejo de excepciones**: fail-closed en general; silenciamiento en hilos (QIE-AUD-713).
- **Persistencia/transacciones/concurrencia**: buena por almacén, defectuosa entre almacenes y en readiness/lock.
- **Escalabilidad**: suficiente para 25 símbolos en paper; la investigación no escala bien a cientos de sesiones sin optimizar el replay.
- **Dependencias**: mínimas (`websocket-client==1.8.0`, fijada); positivo.

## 12. Incertidumbres residuales

- No se verificó en Windows real (DPAPI, `OpenProcess`, PS1); las reproducciones de lock se hicieron en Linux.
- R3 necesitó ensanchar artificialmente la ventana de carrera; la probabilidad real es baja.
- QIE-AUD-709 se confirma por lectura; no se ejecutó una manipulación completa porque exige un runtime con DATASET y CALENDAR registrados.
- Comparación con frameworks no verificada con fuentes en esta sesión.
- El frontend (`qie-frontend`) no se revisó en esta partición.
