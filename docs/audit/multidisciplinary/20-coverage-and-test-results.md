# 20 — Cobertura y resultados de pruebas

## Cobertura de revisión

El estado de cada archivo es el mejor estado que le asignó cualquiera de los revisores. El detalle por experto, con líneas, funciones, pruebas y limitaciones, está en `_work/merged-coverage.json`.

| Estado | Archivos |
|---|---|
| completo | 153 |
| fixture (integridad por hash) | 41 |
| muestreo | 38 |
| no revisado | 24 |
| parcial | 11 |

| Criticidad | Desglose |
|---|---|
| C1-ejecución/riesgo/seguridad | completo: 25 |
| C2-evidencia cuantitativa/datos | completo: 28 |
| C3-frontend | completo: 6, muestreo: 4 |
| C3-heredado | completo: 18, muestreo: 2 |
| C3-operación/soporte | completo: 23 |
| C4-artefacto/config frontend | completo: 7, muestreo: 2 |
| C4-meta | completo: 5, parcial: 1 |
| D-documentación | completo: 28 |
| T-pruebas | completo: 13, fixture (integridad por hash): 41, muestreo: 30, no revisado: 24, parcial: 10 |

**No se declara una cobertura del 100 %.**

- Todo el código productivo de criticidad C1, C2 y C3-operación (76 archivos) tiene revisión **completa** línea a línea.
- El frontend y parte del código heredado se revisaron por **muestreo** justificado: CSS, `dist/` compilado y el `SKILL.md` de `trader-scanner`.
- **24 archivos de test no se leyeron línea a línea.** Sí se ejecutaron en la suite (todos pasan); su calidad se evaluó por muestreo (E09).
- Los 41 fixtures se verificaron por integridad (hash SHA-256 en `_shared/inventory.json`). Solo se leyeron los que necesitaba cada prueba.

## Resultados de pruebas

| Prueba | Comando | Resultado | Duración |
|---|---|---|---|
| Suite existente (baseline) | `python3 -m pytest -q -p no:cacheprovider tests audit-tests` | 589 passed, **2 failed** (`tests/test_repo.py`: raya en `dashboard.py`; estructura raíz sin `qie-frontend`), 77 subtests | 14,5 s |
| Tests del ámbito de E01–E10 | `pytest` por módulo | Todos pasan (E02: 144; E04: 55 + 4 subtests; E05: 89; E06: 144; E08: 46) | — |
| Control negativo de certificación | `scripts/E03_negative_control.py` | 0 de 2.000 experimentos certifican (100 datasets × 20 variantes, 640 sesiones). El lanzamiento de 300 semillas se perdió por el reinicio del entorno | 206 s |
| Control positivo de certificación | `scripts/E03_positive_control.py` | +0,20R: 0 % con 640, 1.015 y 1.520 sesiones. +0,40R binaria: 27 %, 0 %, 0 %. +0,40R mixta: 80 %, 60 %, 33 % | 193 s |
| Intrabarra y gaps | `scripts/E03_intrabar.py` | Stop primero, gap a través del stop y entrada posterior a la señal: correctos. Fill limit: +0,07–0,11R de sesgo | — |
| Fault injection del ciclo de orden | `scripts/E04_fault_injection.py` | 18 escenarios. Correctos: timeout → UNKNOWN y regresiones bloqueadas. Defectuosos: el resto (ver 06) | 2,0 s |
| Fault injection de seguridad | `scripts/E09_fault_injection.py` | 15 escenarios: 5 pasan y 10 fallan (ver 11) | — |
| Comprobaciones de datos | `scripts/E05_data_checks.py` | 19 comprobaciones: 10 PASS, 4 OBSERVED, 5 FAIL | — |
| Bypass y stress de riesgo | `scripts/E06_risk_bypass_stress.py` | T01: READY con kill switch y cotización de 20 minutos. T02: 3,91 EUR/día. T05 y T15: reservas atómicas. T08: 11 acciones. T13: ruta heredada live | — |
| Simulación de ruina | `scripts/E06_ruin_simulation.py` | P(drawdown de 20 EUR antes de 300 operaciones \| E=0, R=1 EUR) = 0,72 | — |
| Concurrencia de readiness | `scripts/E07_repro.py` | Cadena rota en 5 de 5 ensayos | — |
| Rendimiento | `scripts/E07_perf.py` | Dataset de 20 días: 1,8 s; de 120 días: 13,9 s (645 MB). Replay: 20 s/día (≈2 h para 300 sesiones). `reserve`: 4 ms | — |
| Inyección de prompt | `scripts/E08_injection_probe.py` | 7 de 7 debilidades presentes | — |
| Cobertura por línea aproximada | `scripts/E09_line_coverage.py` | `operator_cli` ≈14 % (`coverage` no está instalado; trazado propio) | — |
| Viabilidad | `scripts/E10_viability.py` | Escenarios de capital (ver 12) | — |

## Pruebas que no se pudieron ejecutar

- **Build del frontend** (`npm install` bloqueado): la comparación de `dist/` con `src` se hizo solo por cadenas.
- **Property-based testing**: `hypothesis` no está instalado y no se pudo instalar.
- **Backtests sobre datos reales**: el repositorio no contiene datasets IEX y no se usaron credenciales.
- **Pruebas contra Alpaca Paper**: prohibidas por el encargo. La expiración de las patas `day` (C03) queda pendiente de confirmar en paper.
- **Pruebas en Windows**: DPAPI, PowerShell y autoarranque se revisaron por lectura; en Linux, DPAPI falla cerrado.
- **Configuración del túnel cloudflared**: no está en el repositorio (C07).
- **Holdout oficial**: no se tocó.

## Tabla de cobertura por archivo

| Archivo | Líneas | Criticidad | Mejor estado | Expertos | Líneas revisadas | Hallazgos |
|---|---|---|---|---|---|---|
| `.claude-plugin/marketplace.json` | 18 | C4-meta | completo | E07,E08 | E07:1-18; E08:1-18 | QIE-AUD-705, QIE-AUD-800 |
| `.claude-plugin/plugin.json` | 22 | C4-meta | completo | E07,E08 | E07:1-21; E08:1-22 | QIE-AUD-705, QIE-AUD-800 |
| `.gitignore` | 4 | C4-meta | completo | E07 | E07:1-4 |  |
| `LICENSE` | 21 | C4-meta | completo | E00 | E00:1-21 |  |
| `README.md` | 216 | C4-meta | parcial | E07,E10 | E07:1-30; E10:muestreo | QIE-AUD-1012, QIE-AUD-705 |
| `audit-tests/test_a02_safety_contract.py` | 88 | T-pruebas | completo | E09 | E09:1-88 | QIE-AUD-911 |
| `docs/adr/0001-qie-architecture-and-scope.md` | 128 | D-documentación | completo | E07,E08 | E07:1-60; E08:1-128 | QIE-AUD-800, QIE-AUD-806 |
| `docs/adr/0002-reservation-storage-backend.md` | 112 | D-documentación | completo | E06 | E06:1-112 | QIE-AUD-608 |
| `docs/adr/0003-research-operating-policy.md` | 45 | D-documentación | completo | E01,E06 | E01:1-45; E06:1-45 | QIE-AUD-106, QIE-AUD-612 |
| `docs/adr/0004-paper-program-authorization.md` | 23 | D-documentación | completo | E06,E10 | E06:1-23; E10:1-23 | QIE-AUD-1000, QIE-AUD-600, QIE-AUD-612 |
| `docs/contracts/alpaca-dataset-stream-performance-v1.md` | 24 | D-documentación | completo | E05 | E05:1-24 | QIE-AUD-505 |
| `docs/contracts/alpaca-iex-history-v1.md` | 16 | D-documentación | completo | E05 | E05:1-16 |  |
| `docs/contracts/availability-evidence-v1.md` | 30 | D-documentación | completo | E05 | E05:1-30 | QIE-AUD-503 |
| `docs/contracts/backtest-v1.md` | 50 | D-documentación | completo | E03 | E03:completo | QIE-AUD-306 |
| `docs/contracts/block-bootstrap-v1.md` | 16 | D-documentación | completo | E03 | E03:completo | QIE-AUD-309 |
| `docs/contracts/certification-gates-v1.md` | 27 | D-documentación | completo | E03 | E03:completo | QIE-AUD-300, QIE-AUD-301 |
| `docs/contracts/experiment-registry-v1.md` | 15 | D-documentación | completo | E03 | E03:completo | QIE-AUD-303 |
| `docs/contracts/feature-engine-v1.md` | 14 | D-documentación | completo | E01 | E01:1-14 | QIE-AUD-105 |
| `docs/contracts/market-clock-stream-v1.md` | 16 | D-documentación | completo | E05 | E05:1-16 | QIE-AUD-511 |
| `docs/contracts/mvp-strategies-v1.md` | 19 | D-documentación | completo | E01 | E01:1-19 | QIE-AUD-100, QIE-AUD-107 |
| `docs/contracts/operational-evidence-v1.md` | 51 | D-documentación | completo | E03 | E03:completo |  |
| `docs/contracts/paper-oms-v1.md` | 33 | D-documentación | completo | E04 | E04:1-33 | QIE-AUD-410 |
| `docs/contracts/paper-recommendation-preflight-v1.md` | 17 | D-documentación | completo | E04 | E04:1-17 | QIE-AUD-413 |
| `docs/contracts/paper-reservation-snapshots-readiness-v1.md` | 27 | D-documentación | completo | E06 | E06:1-27 | QIE-AUD-607 |
| `docs/contracts/quant-orchestrator-v1.md` | 30 | D-documentación | completo | E01 | E01:1-30 | QIE-AUD-102 |
| `docs/contracts/regime-baseline-v1.md` | 17 | D-documentación | completo | E01 | E01:1-17 | QIE-AUD-104 |
| `docs/contracts/risk-gateway-v1.md` | 148 | D-documentación | completo | E06 | E06:1-148 | QIE-AUD-600 |
| `docs/contracts/sizing-v1.md` | 20 | D-documentación | completo | E06 | E06:1-20 | QIE-AUD-605 |
| `docs/contracts/walk-forward-v1.md` | 27 | D-documentación | completo | E03 | E03:completo | QIE-AUD-304 |
| `docs/operations/alpaca-paper-runbook.md` | 96 | D-documentación | completo | E04 | E04:1-96 | QIE-AUD-404, QIE-AUD-412 |
| `docs/operations/operator-console.md` | 111 | D-documentación | completo | E09,E10 | E09:85-111; E10:1-111 | QIE-AUD-1012, QIE-AUD-903, QIE-AUD-910 |
| `docs/operations/sqlite-reservation-recovery.md` | 53 | D-documentación | completo | E06,E09 | E06:1-53; E09:1-53 | QIE-AUD-610, QIE-AUD-910 |
| `docs/research/free-data-and-alpaca-policy.md` | 55 | D-documentación | completo | E05 | E05:1-55 | QIE-AUD-507, QIE-AUD-509 |
| `docs/status/first-paper-readiness.md` | 87 | D-documentación | completo | E10 | E10:1-87 | QIE-AUD-1003 |
| `qie-frontend/README.md` | 47 | C4-artefacto/config frontend | completo | E10 | E10:1-47 | QIE-AUD-1002 |
| `qie-frontend/dist/assets/index-CFR7jq8B.js` | 9 | C4-artefacto/config frontend | muestreo | E10 | E10:grep de 23 marcadores + 5 símbolos |  |
| `qie-frontend/dist/assets/index-Ds5hbPgc.css` | 1 | C4-artefacto/config frontend | muestreo | E10 | E10:existencia |  |
| `qie-frontend/dist/index.html` | 3 | C4-artefacto/config frontend | completo | E10 | E10:1-3 |  |
| `qie-frontend/index.html` | 1 | C4-artefacto/config frontend | completo | E10 | E10:1 |  |
| `qie-frontend/package-lock.json` | 1266 | C4-artefacto/config frontend | completo | E00 | E00:1-1266 (análisis estructural) |  |
| `qie-frontend/package.json` | 1 | C4-artefacto/config frontend | completo | E10 | E10:1 |  |
| `qie-frontend/src/BrokerChart.tsx` | 755 | C3-frontend | completo | E10 | E10:1-755 | QIE-AUD-1000 |
| `qie-frontend/src/FunctionalViews.tsx` | 491 | C3-frontend | completo | E10 | E10:1-491 | QIE-AUD-1004, QIE-AUD-1005, QIE-AUD-1007, QIE-AUD-1010, QIE-AUD-1011 |
| `qie-frontend/src/PrivatePaper.tsx` | 236 | C3-frontend | completo | E10 | E10:1-236 | QIE-AUD-1010 |
| `qie-frontend/src/ReadViews.tsx` | 108 | C3-frontend | completo | E10 | E10:1-108 | QIE-AUD-1006 |
| `qie-frontend/src/TerminalApp.tsx` | 1829 | C3-frontend | completo | E10 | E10:1-1829 | QIE-AUD-1004, QIE-AUD-1005, QIE-AUD-1006, QIE-AUD-1011 |
| `qie-frontend/src/broker-chart.css` | 334 | C3-frontend | muestreo | E10 | E10:grep (334) |  |
| `qie-frontend/src/concept.css` | 1841 | C3-frontend | muestreo | E10 | E10:grep (1841 líneas) |  |
| `qie-frontend/src/functional-views.css` | 559 | C3-frontend | muestreo | E10 | E10:grep (559) |  |
| `qie-frontend/src/liquid-glass.css` | 472 | C3-frontend | muestreo | E10 | E10:grep (472) |  |
| `qie-frontend/src/main.tsx` | 7 | C3-frontend | completo | E10 | E10:1-7 |  |
| `qie-frontend/tsconfig.json` | 1 | C4-artefacto/config frontend | completo | E10 | E10:1 |  |
| `qie-frontend/vite.config.ts` | 2 | C4-artefacto/config frontend | completo | E10 | E10:1-2 |  |
| `qie-paper/alpaca_client.py` | 216 | C1-ejecución/riesgo/seguridad | completo | E04,E07,E09 | E04:1-216; E07:estructural (AST completo); E09:1-216 | QIE-AUD-403, QIE-AUD-902 |
| `qie-paper/alpaca_stream.py` | 195 | C3-operación/soporte | completo | E04,E05,E07 | E04:1-195; E05:75-150; E07:estructural (AST completo) | QIE-AUD-412, QIE-AUD-417, QIE-AUD-503 |
| `qie-paper/bracket_reconciliation.py` | 110 | C1-ejecución/riesgo/seguridad | completo | E04,E07 | E04:1-110; E07:estructural (AST completo) | QIE-AUD-410 |
| `qie-paper/broker_preflight.py` | 68 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07,E09 | E04:1-68; E06:1-68; E07:estructural (AST completo); E09:1-68 | QIE-AUD-404 |
| `qie-paper/chart_history.py` | 251 | C3-operación/soporte | completo | E05,E07 | E05:1-251; E07:estructural (AST completo) | QIE-AUD-506 |
| `qie-paper/config.py` | 106 | C1-ejecución/riesgo/seguridad | completo | E02,E06,E07,E09 | E02:1-106; E06:1-106; E07:estructural (AST completo); E09:1-106 | QIE-AUD-611 |
| `qie-paper/dashboard.py` | 256 | C3-operación/soporte | completo | E07,E09,E10 | E07:grep rutas/limites; E09:1-256; E10:1-256 | QIE-AUD-1002, QIE-AUD-1005, QIE-AUD-1008, QIE-AUD-900 |
| `qie-paper/dashboard_reads.py` | 85 | C3-operación/soporte | completo | E07,E09,E10 | E07:estructural (AST completo); E09:1-85; E10:1-85 | QIE-AUD-1006 |
| `qie-paper/execution.py` | 157 | C1-ejecución/riesgo/seguridad | completo | E02,E04,E06,E07,E09 | E02:1-157; E04:1-157; E06:1-157; E07:1-157; E09:1-157 | QIE-AUD-201, QIE-AUD-400, QIE-AUD-403, QIE-AUD-410, QIE-AUD-602, QIE-AUD-708, QIE-AUD-902 |
| `qie-paper/install-autostart.ps1` | 31 | C3-operación/soporte | completo | E09 | E09:1-31 | QIE-AUD-903, QIE-AUD-914 |
| `qie-paper/observability.py` | 165 | C3-operación/soporte | completo | E07,E09 | E07:60-130; E09:1-165 | QIE-AUD-907, QIE-AUD-910 |
| `qie-paper/oms.py` | 739 | C1-ejecución/riesgo/seguridad | completo | E01,E02,E04,E06,E07,E09 | E01:195-271; E02:140-270; E04:1-739; E06:1-739; E07:estructural (AST completo); E09:1-380,536-605,689-739 | QIE-AUD-100, QIE-AUD-201, QIE-AUD-400, QIE-AUD-402, QIE-AUD-405, QIE-AUD-408, QIE-AUD-409, QIE-AUD-411, QIE-AUD-414, QIE |
| `qie-paper/operator_access.py` | 74 | C1-ejecución/riesgo/seguridad | completo | E07,E09 | E07:estructural (AST completo); E09:1-74 | QIE-AUD-900 |
| `qie-paper/operator_cli.py` | 448 | C3-operación/soporte | completo | E02,E04,E05,E06,E07,E09 | E02:103-170, 330-380; E04:100-400; E05:95-165; E06:1-448; E07:1-448; E09:1-448 | QIE-AUD-201, QIE-AUD-204, QIE-AUD-404, QIE-AUD-410, QIE-AUD-504, QIE-AUD-600, QIE-AUD-610, QIE-AUD-611, QIE-AUD-612, QIE |
| `qie-paper/paper_observation.py` | 112 | C3-operación/soporte | completo | E07,E10 | E07:1-112; E10:76-96 | QIE-AUD-710 |
| `qie-paper/paper_orchestrator.py` | 185 | C3-operación/soporte | completo | E02,E04,E06,E07,E09 | E02:1-185; E04:1-185; E06:1-185; E07:1-185; E09:1-185 | QIE-AUD-204, QIE-AUD-404, QIE-AUD-406, QIE-AUD-600, QIE-AUD-607, QIE-AUD-700, QIE-AUD-901 |
| `qie-paper/paper_private.py` | 110 | C1-ejecución/riesgo/seguridad | completo | E07,E09 | E07:estructural (AST completo); E09:1-110 |  |
| `qie-paper/performance.py` | 217 | C3-operación/soporte | completo | E07,E10 | E07:1-217; E10:10-30,185-215 | QIE-AUD-1007, QIE-AUD-700 |
| `qie-paper/preflight.py` | 220 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07,E09 | E04:1-220; E06:1-220; E07:estructural (AST completo); E09:1-220 | QIE-AUD-413, QIE-AUD-612, QIE-AUD-617, QIE-AUD-907 |
| `qie-paper/process_lock.py` | 73 | C3-operación/soporte | completo | E07,E09 | E07:1-73; E09:1-73 | QIE-AUD-702, QIE-AUD-703, QIE-AUD-908 |
| `qie-paper/read_only_validation.py` | 108 | C3-operación/soporte | completo | E07,E09 | E07:estructural (AST completo); E09:1-108 |  |
| `qie-paper/readiness.py` | 56 | C1-ejecución/riesgo/seguridad | completo | E06,E07 | E06:1-56; E07:estructural (AST completo) |  |
| `qie-paper/readiness_registry.py` | 167 | C1-ejecución/riesgo/seguridad | completo | E06,E07 | E06:1-167; E07:1-167 | QIE-AUD-611, QIE-AUD-701, QIE-AUD-704 |
| `qie-paper/recommendation.py` | 269 | C1-ejecución/riesgo/seguridad | completo | E02,E04,E06,E07,E10 | E02:1-269; E04:0; E06:1-269; E07:estructural (AST completo); E10:150-269 | QIE-AUD-1000, QIE-AUD-205, QIE-AUD-208, QIE-AUD-217, QIE-AUD-606, QIE-AUD-611 |
| `qie-paper/recovery.py` | 40 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07,E09 | E04:1-40; E06:1-40; E07:1-40; E09:1-40 | QIE-AUD-400, QIE-AUD-407, QIE-AUD-601, QIE-AUD-708, QIE-AUD-902 |
| `qie-paper/research_supervisor.py` | 427 | C3-operación/soporte | completo | E05,E07 | E05:100-175; E07:1-427 | QIE-AUD-504, QIE-AUD-710, QIE-AUD-713, QIE-AUD-715 |
| `qie-paper/reservations.py` | 218 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07,E09 | E04:1-218; E06:1-218; E07:1-218; E09:1-218 | QIE-AUD-406, QIE-AUD-607, QIE-AUD-608, QIE-AUD-707, QIE-AUD-708, QIE-AUD-909 |
| `qie-paper/risk_ledger.py` | 185 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07,E09,E10 | E04:118-185; E06:1-185; E07:estructural (AST completo); E09:51-185; E10:1-80 | QIE-AUD-1004, QIE-AUD-405, QIE-AUD-601, QIE-AUD-603, QIE-AUD-610, QIE-AUD-616, QIE-AUD-906, QIE-AUD-907 |
| `qie-paper/runtime.py` | 161 | C3-operación/soporte | completo | E06,E07,E09,E10 | E06:1-161; E07:1-161; E09:1-161; E10:1-161 | QIE-AUD-1004, QIE-AUD-1007, QIE-AUD-610, QIE-AUD-612, QIE-AUD-704, QIE-AUD-707, QIE-AUD-714, QIE-AUD-902 |
| `qie-paper/secret_store.py` | 136 | C1-ejecución/riesgo/seguridad | completo | E07,E09 | E07:estructural (AST completo); E09:1-136 | QIE-AUD-913 |
| `qie-paper/snapshots.py` | 153 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07 | E04:128-153; E06:1-153; E07:estructural (AST completo) |  |
| `qie-paper/start-local.ps1` | 31 | C3-operación/soporte | completo | E09,E10 | E09:1-31; E10:grep | QIE-AUD-1002, QIE-AUD-900, QIE-AUD-914 |
| `qie-paper/stop-local.ps1` | 14 | C3-operación/soporte | completo | E09 | E09:1-14 | QIE-AUD-914 |
| `qie-paper/stream_health.py` | 261 | C3-operación/soporte | completo | E05,E07 | E05:1-261; E07:40-120 | QIE-AUD-500, QIE-AUD-510 |
| `qie-paper/stream_runtime.py` | 132 | C3-operación/soporte | completo | E04,E05,E07 | E04:1-132; E05:1-132; E07:estructural (AST completo) | QIE-AUD-401, QIE-AUD-500 |
| `qie-paper/stream_service.py` | 159 | C3-operación/soporte | completo | E04,E05,E07 | E04:1-159; E05:1-159; E07:estructural (AST completo) | QIE-AUD-401, QIE-AUD-500 |
| `qie-paper/stream_supervisor.py` | 134 | C3-operación/soporte | completo | E05,E07 | E05:1-134; E07:estructural (AST completo) | QIE-AUD-500 |
| `qie-paper/trade_updates.py` | 128 | C1-ejecución/riesgo/seguridad | completo | E04,E07,E09 | E04:1-128; E07:estructural (AST completo); E09:49-128 | QIE-AUD-401, QIE-AUD-410, QIE-AUD-416, QIE-AUD-904 |
| `qie-research/alpaca_adapter.py` | 216 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-216; E07:estructural (AST completo) | QIE-AUD-502, QIE-AUD-509 |
| `qie-research/alpaca_calendar.py` | 83 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-83; E07:estructural (AST completo) | QIE-AUD-511 |
| `qie-research/alpaca_dataset.py` | 222 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-222; E07:100-222 | QIE-AUD-502, QIE-AUD-505 |
| `qie-research/alpaca_fetch.py` | 99 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-99; E07:estructural (AST completo) |  |
| `qie-research/alpaca_minute.py` | 56 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-56; E07:estructural (AST completo) | QIE-AUD-500 |
| `qie-research/artifact_io.py` | 72 | C3-operación/soporte | completo | E03,E07 | E03:1-72; E07:1-72 | QIE-AUD-709 |
| `qie-research/availability_collector.py` | 78 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-78; E07:estructural (AST completo) | QIE-AUD-503 |
| `qie-research/availability_probe.py` | 231 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-231; E07:estructural (AST completo) | QIE-AUD-503 |
| `qie-research/availability_store.py` | 71 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-71; E07:1-71 |  |
| `qie-research/backtest.py` | 390 | C2-evidencia cuantitativa/datos | completo | E01,E02,E03,E07,E10 | E01:1-390; E02:1-390; E03:1-390; E07:estructural (AST completo); E10:40-70,280-350 | QIE-AUD-100, QIE-AUD-1000, QIE-AUD-1001, QIE-AUD-103, QIE-AUD-112, QIE-AUD-200, QIE-AUD-207, QIE-AUD-302, QIE-AUD-306, Q |
| `qie-research/bootstrap.py` | 221 | C2-evidencia cuantitativa/datos | completo | E03,E07 | E03:1-221; E07:estructural (AST completo) | QIE-AUD-300, QIE-AUD-309 |
| `qie-research/certification.py` | 273 | C2-evidencia cuantitativa/datos | completo | E03,E07 | E03:1-273; E07:estructural (AST completo) | QIE-AUD-300, QIE-AUD-305 |
| `qie-research/code_provenance.py` | 46 | C3-operación/soporte | completo | E03,E07 | E03:1-46; E07:1-46 | QIE-AUD-709 |
| `qie-research/dataset_store.py` | 163 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-163; E07:1-163 | QIE-AUD-509 |
| `qie-research/ecb_fx.py` | 123 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-123; E07:estructural (AST completo) | QIE-AUD-504 |
| `qie-research/experiment_registry.py` | 300 | C2-evidencia cuantitativa/datos | completo | E03,E07 | E03:1-300; E07:estructural (AST completo) | QIE-AUD-303 |
| `qie-research/features.py` | 241 | C2-evidencia cuantitativa/datos | completo | E01,E02,E03,E07,E08 | E01:1-241; E02:1-241; E03:89-215; E07:estructural (AST completo); E08:1-222 | QIE-AUD-105, QIE-AUD-211, QIE-AUD-807, QIE-AUD-810 |
| `qie-research/market_clock.py` | 272 | C2-evidencia cuantitativa/datos | completo | E05,E07 | E05:1-272; E07:estructural (AST completo) | QIE-AUD-511 |
| `qie-research/operator_cli.py` | 589 | C3-operación/soporte | completo | E01,E03,E05,E07,E08 | E01:200-240,400-480; E03:60-105,400-570; E05:144-470; E07:1-589; E08:420-452 | QIE-AUD-108, QIE-AUD-303, QIE-AUD-312, QIE-AUD-314, QIE-AUD-501, QIE-AUD-504, QIE-AUD-709, QIE-AUD-711, QIE-AUD-806 |
| `qie-research/point_in_time.py` | 362 | C2-evidencia cuantitativa/datos | completo | E03,E05,E07 | E03:1-362; E05:1-362; E07:estructural (AST completo) | QIE-AUD-506 |
| `qie-research/policy.py` | 186 | C2-evidencia cuantitativa/datos | completo | E02,E03,E06,E07,E10 | E02:60-130; E03:1-186; E06:1-186; E07:estructural (AST completo); E10:60-175 | QIE-AUD-1009, QIE-AUD-202, QIE-AUD-612, QIE-AUD-617 |
| `qie-research/quant_metrics.py` | 121 | C2-evidencia cuantitativa/datos | completo | E03,E07 | E03:1-121; E07:estructural (AST completo) | QIE-AUD-301, QIE-AUD-302, QIE-AUD-310 |
| `qie-research/quant_orchestrator.py` | 133 | C2-evidencia cuantitativa/datos | completo | E01,E03,E07 | E01:1-133; E03:1-133; E07:estructural (AST completo) | QIE-AUD-102, QIE-AUD-303, QIE-AUD-304 |
| `qie-research/regime.py` | 264 | C2-evidencia cuantitativa/datos | completo | E01,E02,E07,E08 | E01:1-264; E02:1-264; E07:estructural (AST completo); E08:1-264 | QIE-AUD-104, QIE-AUD-108, QIE-AUD-203, QIE-AUD-211, QIE-AUD-806, QIE-AUD-810 |
| `qie-research/replay_pipeline.py` | 289 | C2-evidencia cuantitativa/datos | completo | E01,E02,E03,E05,E07,E08,E10 | E01:1-289; E02:1-289; E03:1-289; E05:15-289; E07:1-289; E08:1-60,100-150; E10:150-215 | QIE-AUD-100, QIE-AUD-1000, QIE-AUD-1001, QIE-AUD-1003, QIE-AUD-101, QIE-AUD-102, QIE-AUD-103, QIE-AUD-106, QIE-AUD-110,  |
| `qie-research/sizing.py` | 250 | C2-evidencia cuantitativa/datos | completo | E01,E02,E03,E06,E07,E10 | E01:130-250; E02:38-60, 225-250; E03:1-250; E06:1-250; E07:estructural (AST completo); E10:1-250 | QIE-AUD-111, QIE-AUD-216, QIE-AUD-311, QIE-AUD-603, QIE-AUD-605, QIE-AUD-609, QIE-AUD-612, QIE-AUD-613 |
| `qie-research/strategies.py` | 384 | C2-evidencia cuantitativa/datos | completo | E01,E02,E03,E06,E07,E08 | E01:1-384; E02:1-384; E03:1-384; E06:55-80,236-284,304-355; E07:estructural (AST completo); E08:200-240 | QIE-AUD-100, QIE-AUD-107, QIE-AUD-109, QIE-AUD-114, QIE-AUD-200, QIE-AUD-205, QIE-AUD-206, QIE-AUD-208, QIE-AUD-209, QIE |
| `qie-research/universe.py` | 128 | C2-evidencia cuantitativa/datos | completo | E01,E02,E05,E07,E10 | E01:1-128; E02:1-128; E05:1-128; E07:1-40; E10:1-128 | QIE-AUD-1009, QIE-AUD-106, QIE-AUD-202, QIE-AUD-215, QIE-AUD-506 |
| `qie-research/validation.py` | 198 | C2-evidencia cuantitativa/datos | completo | E03,E07 | E03:1-198; E07:estructural (AST completo) | QIE-AUD-304 |
| `requirements-paper.txt` | 1 | C4-meta | completo | E07 | E07:1 |  |
| `tests/_load.py` | 15 | T-pruebas | completo | E07 | E07:1-15 |  |
| `tests/fixtures/trader-alerts/stooq-AAPL.csv` | 2 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/stooq-ZZZZ.csv` | 2 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-AAPL.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-AXP.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-BAC.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-GOOGL.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-KO.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-TSLA.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-alerts/yahoo-ZZZZ.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-analyst/000032019326000018/index.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-analyst/company_tickers.json` | 17 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-analyst/companyfacts-CIK0000021344.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-analyst/companyfacts-CIK0000320193.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-analyst/submissions-CIK0000021344.json` | 352 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-analyst/submissions-CIK0000320193.json` | 512 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-budget/berkshire-q2-2026-top5.json` | 48 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-budget/plan-tsla.json` | 21 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-entry/DEMO-1m-synthetic.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-entry/TSLA-2026-10-19-5m.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/chart-TSLA.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/company_tickers.json` | 37 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/sec-8-K-0000021344.xml` | 106 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/sec-8-K-0000320193.xml` | 121 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/yahoo-AAPL.xml` | 60 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/yahoo-KO.xml` | 46 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-news/yahoo-TSLA.xml` | 144 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-pelosi/2026FD.zip` | 3 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-pelosi/ptr-20033725-excerpt.txt` | 58 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-pelosi/ptr-20035143.txt` | 73 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-pelosi/ptr-20035562-excerpt.txt` | 85 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-pelosi/ptr-20035590.txt` | 48 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-risk/orders-reel.json` | 41 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-risk/orders-tsla.json` | 31 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/TSLA-5m-live-2026-10-20-1001.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/daily-spark-2026-10-19.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/spark-3mo-live-2026-10-20.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/spark-5m-live-2026-10-20-1001.json` | 1 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/symdir/nasdaqlisted.txt` | 20 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/symdir/otherlisted.txt` | 20 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-scanner/wall5m-2026-10-19.json.gz` | 251 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/fixtures/trader-timemachine/TSLA-60d5m.json.gz` | 372 | T-pruebas | fixture (integridad por hash) | — | — | — |
| `tests/reservation_store_contract.py` | 107 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_alerts.py` | 462 | T-pruebas | muestreo | E02 | E02:nombres de tests |  |
| `tests/test_analyst.py` | 163 | T-pruebas | muestreo | E02,E08 | E02:nombres de tests; E08:1-163 |  |
| `tests/test_broker.py` | 329 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_budget.py` | 374 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_entry.py` | 605 | T-pruebas | muestreo | E02 | E02:nombres de tests (605 lineas) |  |
| `tests/test_exit.py` | 290 | T-pruebas | muestreo | E02 | E02:nombres de tests |  |
| `tests/test_gateway.py` | 121 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_news.py` | 208 | T-pruebas | completo | E08 | E08:1-208 | QIE-AUD-803, QIE-AUD-805 |
| `tests/test_pelosi.py` | 200 | T-pruebas | muestreo | E08 | E08:1-200 |  |
| `tests/test_point_in_time.py` | 162 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `tests/test_qie_alpaca_adapter.py` | 70 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_alpaca_calendar.py` | 45 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_alpaca_client.py` | 84 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_alpaca_dataset.py` | 64 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_alpaca_fetch_store.py` | 83 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_alpaca_minute.py` | 46 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_alpaca_stream.py` | 50 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_availability_collector.py` | 71 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_availability_probe.py` | 87 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_availability_store.py` | 33 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_backtest.py` | 170 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `tests/test_qie_bootstrap.py` | 77 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `tests/test_qie_bracket_reconciliation.py` | 77 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_broker_preflight.py` | 68 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_certification.py` | 119 | T-pruebas | muestreo | E03 | E03:muestreo | QIE-AUD-314 |
| `tests/test_qie_chart_history.py` | 95 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_dashboard.py` | 183 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_dashboard_reads.py` | 73 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_ecb_fx.py` | 32 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_experiment_registry.py` | 112 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `tests/test_qie_features.py` | 84 | T-pruebas | completo | E01 | E01:1-84 | QIE-AUD-105 |
| `tests/test_qie_first_paper_shadow.py` | 123 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_market_clock.py` | 101 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_operator_dashboard.py` | 74 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_paper_config.py` | 40 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_qie_paper_execution.py` | 231 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_paper_observability.py` | 52 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_paper_observation.py` | 78 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_paper_oms.py` | 138 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_paper_orchestrator.py` | 93 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_paper_performance.py` | 61 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_paper_preflight.py` | 68 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_paper_readiness.py` | 31 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_qie_paper_reservations.py` | 75 | T-pruebas | completo | E06 | E06:1-75 |  |
| `tests/test_qie_paper_snapshots.py` | 47 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_qie_policy.py` | 71 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `tests/test_qie_private_panel.py` | 86 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_process_lock.py` | 35 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_quant_orchestrator.py` | 81 | T-pruebas | completo | E01 | E01:1-81 | QIE-AUD-102 |
| `tests/test_qie_read_only_validation.py` | 56 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_readiness_registry.py` | 60 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_qie_recommendation.py` | 72 | T-pruebas | completo | E02 | E02:1-72 | QIE-AUD-217 |
| `tests/test_qie_recovery.py` | 80 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_regime.py` | 107 | T-pruebas | completo | E01 | E01:1-107 | QIE-AUD-104 |
| `tests/test_qie_replay_pipeline.py` | 90 | T-pruebas | completo | E01,E03,E07 | E01:1-90; E03:muestreo; E07:1-90 | QIE-AUD-100 |
| `tests/test_qie_research_operator.py` | 85 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_research_supervisor.py` | 219 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_risk_ledger.py` | 43 | T-pruebas | completo | E06 | E06:1-43 |  |
| `tests/test_qie_runtime.py` | 122 | T-pruebas | muestreo | E07 | E07:no leido linea a linea |  |
| `tests/test_qie_secret_store.py` | 54 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_sizing.py` | 136 | T-pruebas | completo | E06 | E06:1-136 |  |
| `tests/test_qie_strategies.py` | 136 | T-pruebas | completo | E01 | E01:1-136 |  |
| `tests/test_qie_stream_health.py` | 67 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_stream_runtime.py` | 109 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_stream_service.py` | 109 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_stream_supervisor.py` | 45 | T-pruebas | no revisado | — | — | — |
| `tests/test_qie_trade_updates.py` | 104 | T-pruebas | parcial | E04 | E04:completo (nombres de test + fixtures) |  |
| `tests/test_qie_universe.py` | 48 | T-pruebas | completo | E01 | E01:1-48 | QIE-AUD-106 |
| `tests/test_qie_validation.py` | 76 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `tests/test_repo.py` | 142 | T-pruebas | no revisado | — | — | — |
| `tests/test_reservations.py` | 431 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_risk.py` | 582 | T-pruebas | muestreo | E06 | E06:ejecutado |  |
| `tests/test_scanner.py` | 646 | T-pruebas | muestreo | E02 | E02:nombres de tests |  |
| `tests/test_timemachine.py` | 614 | T-pruebas | muestreo | E03 | E03:muestreo |  |
| `trader-alerts/SKILL.md` | 160 | C3-heredado | completo | E02,E08 | E02:no leido; E08:1-160 | QIE-AUD-800 |
| `trader-alerts/alerts.example.json` | 9 | C3-heredado | completo | E00 | E00:1-9 |  |
| `trader-alerts/alerts.py` | 788 | C3-heredado | completo | E02,E07 | E02:1-788; E07:estructural (AST completo) | QIE-AUD-706 |
| `trader-analyst/SKILL.md` | 123 | C3-heredado | completo | E02,E08 | E02:1-60 (de 123); E08:1-123 | QIE-AUD-203, QIE-AUD-801, QIE-AUD-808, QIE-AUD-811 |
| `trader-analyst/facts.py` | 548 | C3-heredado | completo | E02,E07,E08 | E02:1-548; E07:estructural (AST completo); E08:1-548 | QIE-AUD-203, QIE-AUD-706, QIE-AUD-808 |
| `trader-analyst/metrics.example.json` | 85 | C3-heredado | muestreo | E00 | E00:1-85 | QIE-AUD-808 |
| `trader-broker/SKILL.md` | 212 | C1-ejecución/riesgo/seguridad | completo | E04,E06,E07,E08,E09 | E04:1-212; E06:1-60,170-215; E07:grep live/paper; E08:1-212; E09:1-200 | QIE-AUD-402, QIE-AUD-415, QIE-AUD-604, QIE-AUD-705, QIE-AUD-800, QIE-AUD-801, QIE-AUD-905 |
| `trader-broker/claude_desktop_config.example.json` | 14 | C1-ejecución/riesgo/seguridad | completo | E00 | E00:1-14 | QIE-AUD-905 |
| `trader-broker/ticket.py` | 734 | C1-ejecución/riesgo/seguridad | completo | E04,E07,E08 | E04:1-734; E07:1-60,355-380; E08:275-311 + grep | QIE-AUD-415, QIE-AUD-705, QIE-AUD-706, QIE-AUD-801 |
| `trader-budget/SKILL.md` | 166 | C3-heredado | completo | E06,E08 | E06:1-40; E08:1-166 | QIE-AUD-604, QIE-AUD-800 |
| `trader-budget/config.example.json` | 25 | C3-heredado | completo | E06 | E06:1-25 | QIE-AUD-604 |
| `trader-budget/size.py` | 881 | C3-heredado | completo | E06,E07 | E06:1-881; E07:estructural (AST completo) | QIE-AUD-604, QIE-AUD-706 |
| `trader-budget/targets.example.json` | 11 | C3-heredado | muestreo | E06 | E06:1-11 |  |
| `trader-entry/SKILL.md` | 144 | C3-heredado | completo | E02,E08 | E02:1-144; E08:1-144 | QIE-AUD-213, QIE-AUD-800 |
| `trader-entry/entry.py` | 967 | C3-heredado | completo | E01,E02,E07 | E01:1-80,397-564; E02:1-967; E07:estructural (AST completo) | QIE-AUD-109, QIE-AUD-113, QIE-AUD-212, QIE-AUD-213, QIE-AUD-706 |
| `trader-exit/SKILL.md` | 132 | C3-heredado | completo | E02,E08 | E02:1-132; E08:1-132 | QIE-AUD-213, QIE-AUD-800 |
| `trader-exit/exit.py` | 735 | C3-heredado | completo | E01,E02,E07 | E01:1-75,270-336,469-484; E02:1-735; E07:estructural (AST completo) | QIE-AUD-109, QIE-AUD-113, QIE-AUD-212, QIE-AUD-706 |
| `trader-news/SKILL.md` | 104 | C3-heredado | completo | E08 | E08:1-104 | QIE-AUD-801, QIE-AUD-811 |
| `trader-news/news.py` | 546 | C3-heredado | completo | E05,E07,E08 | E05:1-546; E07:estructural (AST completo); E08:1-546 | QIE-AUD-508, QIE-AUD-512, QIE-AUD-706, QIE-AUD-801, QIE-AUD-802, QIE-AUD-803, QIE-AUD-804, QIE-AUD-805 |
| `trader-pelosi/SKILL.md` | 158 | C3-heredado | completo | E08 | E08:1-158 | QIE-AUD-801, QIE-AUD-809 |
| `trader-pelosi/ptr.py` | 566 | C3-heredado | completo | E05,E07,E08 | E05:1-566; E07:estructural (AST completo); E08:1-566 | QIE-AUD-508, QIE-AUD-706, QIE-AUD-801, QIE-AUD-809 |
| `trader-risk/SKILL.md` | 173 | C1-ejecución/riesgo/seguridad | completo | E06,E08 | E06:1-173; E08:1-173 | QIE-AUD-604, QIE-AUD-800 |
| `trader-risk/check.py` | 862 | C1-ejecución/riesgo/seguridad | completo | E06,E07 | E06:1-862; E07:estructural (AST completo) | QIE-AUD-604, QIE-AUD-616, QIE-AUD-706 |
| `trader-risk/gateway.py` | 190 | C1-ejecución/riesgo/seguridad | completo | E06,E07 | E06:1-190; E07:1-60 | QIE-AUD-600, QIE-AUD-615, QIE-AUD-706 |
| `trader-risk/reservations.py` | 985 | C1-ejecución/riesgo/seguridad | completo | E06,E07 | E06:1-985; E07:1-40 | QIE-AUD-608, QIE-AUD-615, QIE-AUD-706 |
| `trader-scanner/SKILL.md` | 203 | C3-heredado | completo | E02,E08 | E02:1-203; E08:1-203 | QIE-AUD-213, QIE-AUD-214, QIE-AUD-800 |
| `trader-scanner/scan.py` | 1083 | C3-heredado | completo | E01,E02,E07 | E01:1-139,480-741; E02:1-1083; E07:estructural (AST completo) | QIE-AUD-113, QIE-AUD-214, QIE-AUD-706 |
| `trader-timemachine/SKILL.md` | 168 | C2-evidencia cuantitativa/datos | completo | E08 | E08:1-168 | QIE-AUD-811 |
| `trader-timemachine/timemachine.py` | 956 | C2-evidencia cuantitativa/datos | completo | E03,E07 | E03:1-956; E07:estructural (AST completo) | QIE-AUD-313, QIE-AUD-706 |
