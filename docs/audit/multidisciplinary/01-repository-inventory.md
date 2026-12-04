# 01 — Inventario del repositorio y baseline reproducible

## Identificación

| Campo | Valor |
|---|---|
| Repositorio | https://github.com/RobyBaltaretu/QIE-Trading |
| Rama | `main` (única rama remota) |
| Commit auditado | `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7` |
| Fecha / autor del commit | 2026-12-03 15:11:35 +0100 · "Codex" · *Harden QIE panel reads and preserve observations on transient failures* |
| Cambios locales al iniciar | ninguno (`git status` limpio) |
| Clon | superficial (`--depth 1`): no hay historial para blame ni bisect |
| Archivos versionados | 267 (≈34.000 líneas; 3,4 MB) |
| Inventario con SHA-256 por archivo | `_shared/inventory.json` |

Reproducir el baseline:

```bash
git clone https://github.com/RobyBaltaretu/QIE-Trading && cd QIE-Trading
git checkout 0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7
python3 -m pytest -q -p no:cacheprovider tests audit-tests
# 589 passed, 2 failed, 77 subtests passed (14,5 s, Python 3.13.18, pytest 9.1.1)
```

Los dos fallos están en `tests/test_repo.py`, heredado de day-trader-skill: uno detecta una raya `—` dentro del HTML embebido de `qie-paper/dashboard.py`; el otro exige una lista fija de carpetas raíz que no incluye `qie-frontend`. Es decir, la suite **no está verde en el HEAD** y uno de los tests heredados ya no describe el proyecto (se resuelve en la iniciativa E1 de la hoja de ruta).

## Lenguajes y dependencias

| Área | Tecnología | Dependencias declaradas |
|---|---|---|
| `qie-research`, `qie-paper`, `trader-*` | Python 3 (solo biblioteca estándar) | `requirements-paper.txt`: `websocket-client==1.8.0` (única dependencia de terceros) |
| `qie-frontend` | TypeScript, React 19, Vite 7 | `lightweight-charts ^5.3.0`, `react ^19.2.0`, `react-dom ^19.2.0`; dev: TypeScript 5.9, Vite 7.2, Prettier 3; `package-lock.json` versionado |
| Arranque local | PowerShell (Windows) | `start-local.ps1`, `stop-local.ps1`, `install-autostart.ps1`; venv esperado en `%LOCALAPPDATA%\QIE\.venv` |
| Plugin Claude | `.claude-plugin/plugin.json`, `marketplace.json` | 11 `SKILL.md` de los módulos `trader-*` |

Módulos estándar usados en Python: `sqlite3`, `http.server`, `urllib.request`, `ctypes` (DPAPI), `hmac`, `hashlib`, `secrets`, `threading`, `multiprocessing`, `concurrent.futures`, `subprocess`, `zipfile`, `gzip`, `xml.etree`, `decimal`, `statistics`, `random`. No hay numpy/pandas en producción. No existe CI (no hay `.github/workflows` ni equivalente).

## Puntos de entrada

| Punto de entrada | Tipo | Comandos / función |
|---|---|---|
| `qie-research/operator_cli.py` | CLI investigación | `fetch-historical-unverified`, `fetch-historical-certified`, `fetch-ecb-fx`, `fetch-calendar`, `availability-observe`, `availability-status`, `quant-evaluate-batch`, `pipeline-generate-batch` |
| `qie-paper/operator_cli.py` | CLI paper | `credentials-set`, `credentials-import-environment`, `credentials-status`, `operator-access-show`, `alpaca-validate-readonly`, `stream-observe`, `paper-dry-run`, `status`, `research-status`, `dashboard`, `kill-switch`, `recover`, `cancel-unfilled` |
| `qie-paper/start-local.ps1` | Servicio local | Lanza `operator_cli.py dashboard` en `127.0.0.1:8765`; el comentario indica que reutiliza el puerto de origen de KOGNIT servido por `cloudflared` |
| `qie-paper/install-autostart.ps1` | Autoarranque Windows | Registro de tarea de arranque |
| `trader-*/*.py` (11) | CLIs heredadas | scanner, entry, exit, risk/check, broker/ticket, budget/size, alerts, analyst/facts, news, pelosi/ptr, timemachine |
| `qie-frontend` | SPA | Servida desde `qie-frontend/dist` por `qie-paper/dashboard.py` en `/` y `/app/assets/*` |

## Hosts externos referenciados en código Python

| Host | Apariciones | Uso aparente |
|---|---|---|
| `paper-api.alpaca.markets` | 5 | Trading API paper |
| `data.alpaca.markets` | 5 | Market data (IEX) |
| `api.alpaca.markets` | 1 | Constante `LIVE_HOST` en `qie-paper/config.py:10`, declarada pero no usada (el rechazo lo hace la allowlist positiva de `paper-api`); E09 verificó que no se alcanza desde `qie-paper` (FI-01) |
| `query1/query2.finance.yahoo.com`, `feeds.finance.yahoo.com`, `finance.yahoo.com` | 15 | Datos y noticias en módulos heredados |
| `www.sec.gov`, `data.sec.gov` | 13 | EDGAR (8-K, companyfacts, tickers) |
| `disclosures-clerk.house.gov` | 6 | PTR del Congreso (`trader-pelosi`) |
| `www.ecb.europa.eu` | 2 | Tipos de referencia EUR/USD |
| `stooq.com` | 3 | Precios diarios (alerts) |
| `www.nyse.com`, `www.nasdaqtrader.com` | 4 | Calendario / directorio de símbolos |

## Contratos, decisiones y documentación operativa

- ADR: `0001` arquitectura y alcance (estado *Proposed*), `0002` backend de reservas, `0003` política operativa de investigación, `0004` autorización del programa paper.
- 19 contratos en `docs/contracts/` (backtest, bootstrap, certificación, walk-forward, registro de experimentos, features, régimen, estrategias MVP, sizing, risk gateway, OMS paper, preflight, snapshots/readiness, orquestador, datasets Alpaca, disponibilidad, reloj de mercado, evidencia operativa).
- Operaciones: runbook de Alpaca Paper, consola del operador, recuperación SQLite de reservas.
- `docs/research/free-data-and-alpaca-policy.md`, `docs/status/first-paper-readiness.md`.
- No se encontraron auditorías previas versionadas (solo menciones en ADR-0002 y el estado de readiness).

## Clasificación por criticidad

| Clase | Archivos | Líneas | Contenido |
|---|---|---|---|
| C1 ejecución / riesgo / seguridad | 25 | 6.322 | OMS, ejecución, reservas, risk ledger, gateway, secret store, preflight, reconciliación, broker heredado |
| C2 evidencia cuantitativa / datos | 28 | 6.478 | backtest, bootstrap, certificación, validación, estrategias, features, régimen, sizing, datasets, FX, calendario, Time Machine |
| C3 operación / soporte | 23 | 4.152 | supervisores, stream, dashboard, CLI, observabilidad |
| C3 frontend | 10 | 6.632 | TSX y CSS |
| C3 heredado | 20 | 7.434 | resto de `trader-*` y sus SKILL.md |
| C4 artefactos / config / meta | 15 | 1.613 | `dist/`, `package-lock.json`, plugin, licencias |
| D documentación | 28 | 1.307 | ADR, contratos, operaciones |
| T pruebas | 118 | 13.052 | `tests/`, `audit-tests/`, fixtures |

## Partición de cobertura entre expertos

| Experto | Partición primaria |
|---|---|
| E01 Quant Research | `qie-research/{strategies,features,regime,universe,quant_orchestrator}.py`, contratos de estrategias/features/régimen/orquestador, ADR-0003 |
| E02 Trader intradía | `trader-{entry,exit,scanner,analyst,alerts}`, `qie-paper/recommendation.py` |
| E03 Estadístico | `qie-research/{backtest,bootstrap,certification,validation,quant_metrics,experiment_registry,replay_pipeline,point_in_time,policy,code_provenance,artifact_io}.py`, `trader-timemachine` |
| E04 Microestructura | `qie-paper/{alpaca_client,alpaca_stream,oms,execution,bracket_reconciliation,broker_preflight,preflight,trade_updates,recovery}.py`, `trader-broker` |
| E05 Datos | `qie-research/{alpaca_*,availability_*,dataset_store,ecb_fx,market_clock}.py`, `qie-paper/{chart_history,stream_*}.py`, `trader-news`, `trader-pelosi` (fuentes) |
| E06 CRO | `trader-risk`, `trader-budget`, `qie-paper/{reservations,risk_ledger,snapshots,readiness,readiness_registry,config}.py`, `qie-research/sizing.py`, ADR-0002/0004 |
| E07 Arquitectura | `qie-paper/{runtime,paper_orchestrator,research_supervisor,operator_cli,process_lock,performance,paper_observation}.py`, `qie-research/operator_cli.py`, revisión estructural de todo el Python |
| E08 IA | 11 `SKILL.md`, `.claude-plugin`, inferencia en `trader-{news,analyst,pelosi}` |
| E09 Seguridad/SRE/QA | `qie-paper/{secret_store,operator_access,paper_private,dashboard,dashboard_reads,observability,read_only_validation}.py`, PS1, `audit-tests`, calidad de `tests/` |
| E10 Producto | `qie-frontend/**`, README, consola del operador, readiness |

El detalle por archivo y el estado de revisión están en `20-coverage-and-test-results.md`.

## Tabla completa de archivos versionados

| Archivo | Líneas | Criticidad | SHA-256 (prefijo) |
|---|---|---|---|
| `.claude-plugin/marketplace.json` | 18 | C4-meta | `0f196e3aa28f` |
| `.claude-plugin/plugin.json` | 22 | C4-meta | `38b1716fe9e7` |
| `.gitignore` | 4 | C4-meta | `93efa92cf7ca` |
| `LICENSE` | 21 | C4-meta | `857c8d527680` |
| `README.md` | 216 | C4-meta | `ec48389fea2e` |
| `audit-tests/test_a02_safety_contract.py` | 88 | T-pruebas | `82b8dbf46fc7` |
| `docs/adr/0001-qie-architecture-and-scope.md` | 128 | D-documentación | `9f9a680583d7` |
| `docs/adr/0002-reservation-storage-backend.md` | 112 | D-documentación | `f87589f9c4d1` |
| `docs/adr/0003-research-operating-policy.md` | 45 | D-documentación | `12cdbeb33c13` |
| `docs/adr/0004-paper-program-authorization.md` | 23 | D-documentación | `7c48c21e8f45` |
| `docs/contracts/alpaca-dataset-stream-performance-v1.md` | 24 | D-documentación | `34334e322a89` |
| `docs/contracts/alpaca-iex-history-v1.md` | 16 | D-documentación | `db174754e38c` |
| `docs/contracts/availability-evidence-v1.md` | 30 | D-documentación | `8cf1ea4c40b5` |
| `docs/contracts/backtest-v1.md` | 50 | D-documentación | `cbbc81f2327f` |
| `docs/contracts/block-bootstrap-v1.md` | 16 | D-documentación | `c8398191458d` |
| `docs/contracts/certification-gates-v1.md` | 27 | D-documentación | `57a60628e069` |
| `docs/contracts/experiment-registry-v1.md` | 15 | D-documentación | `146fdbe77105` |
| `docs/contracts/feature-engine-v1.md` | 14 | D-documentación | `a25a58ba456f` |
| `docs/contracts/market-clock-stream-v1.md` | 16 | D-documentación | `0dc3ec5bdd37` |
| `docs/contracts/mvp-strategies-v1.md` | 19 | D-documentación | `e5e293da54e3` |
| `docs/contracts/operational-evidence-v1.md` | 51 | D-documentación | `01e54364c29a` |
| `docs/contracts/paper-oms-v1.md` | 33 | D-documentación | `f3327f739e64` |
| `docs/contracts/paper-recommendation-preflight-v1.md` | 17 | D-documentación | `398f533fde42` |
| `docs/contracts/paper-reservation-snapshots-readiness-v1.md` | 27 | D-documentación | `4e46a5664fc5` |
| `docs/contracts/quant-orchestrator-v1.md` | 30 | D-documentación | `76e27ffb7fca` |
| `docs/contracts/regime-baseline-v1.md` | 17 | D-documentación | `3b972c2214a0` |
| `docs/contracts/risk-gateway-v1.md` | 148 | D-documentación | `e8b94351824a` |
| `docs/contracts/sizing-v1.md` | 20 | D-documentación | `f4a1d47dd096` |
| `docs/contracts/walk-forward-v1.md` | 27 | D-documentación | `21812e459df8` |
| `docs/operations/alpaca-paper-runbook.md` | 96 | D-documentación | `8f523bfbd568` |
| `docs/operations/operator-console.md` | 111 | D-documentación | `da09fe6d1052` |
| `docs/operations/sqlite-reservation-recovery.md` | 53 | D-documentación | `024dec9317fb` |
| `docs/research/free-data-and-alpaca-policy.md` | 55 | D-documentación | `089c1fe9db2b` |
| `docs/status/first-paper-readiness.md` | 87 | D-documentación | `8d8a649bc586` |
| `qie-frontend/README.md` | 47 | C4-artefacto/config frontend | `a2a99a3b896f` |
| `qie-frontend/dist/assets/index-CFR7jq8B.js` | 9 | C4-artefacto/config frontend | `5844d105372f` |
| `qie-frontend/dist/assets/index-Ds5hbPgc.css` | 1 | C4-artefacto/config frontend | `e36151309770` |
| `qie-frontend/dist/index.html` | 3 | C4-artefacto/config frontend | `c4c4a1b7273e` |
| `qie-frontend/index.html` | 1 | C4-artefacto/config frontend | `88bfa6bab1d0` |
| `qie-frontend/package-lock.json` | 1266 | C4-artefacto/config frontend | `15057cef7938` |
| `qie-frontend/package.json` | 1 | C4-artefacto/config frontend | `567d8966c6ce` |
| `qie-frontend/src/BrokerChart.tsx` | 755 | C3-frontend | `12d94e9ffb23` |
| `qie-frontend/src/FunctionalViews.tsx` | 491 | C3-frontend | `6e1a0843fcd1` |
| `qie-frontend/src/PrivatePaper.tsx` | 236 | C3-frontend | `9e4908bcd4ad` |
| `qie-frontend/src/ReadViews.tsx` | 108 | C3-frontend | `aa26d5cdf5ab` |
| `qie-frontend/src/TerminalApp.tsx` | 1829 | C3-frontend | `03d93fd56066` |
| `qie-frontend/src/broker-chart.css` | 334 | C3-frontend | `163d7b4b1c79` |
| `qie-frontend/src/concept.css` | 1841 | C3-frontend | `c52710c9a440` |
| `qie-frontend/src/functional-views.css` | 559 | C3-frontend | `07c353520902` |
| `qie-frontend/src/liquid-glass.css` | 472 | C3-frontend | `17f4bcf76ec6` |
| `qie-frontend/src/main.tsx` | 7 | C3-frontend | `ebae0a52983b` |
| `qie-frontend/tsconfig.json` | 1 | C4-artefacto/config frontend | `d84d2080a710` |
| `qie-frontend/vite.config.ts` | 2 | C4-artefacto/config frontend | `a9b412ca300e` |
| `qie-paper/alpaca_client.py` | 216 | C1-ejecución/riesgo/seguridad | `26ee407f7ff9` |
| `qie-paper/alpaca_stream.py` | 195 | C3-operación/soporte | `2408c616776b` |
| `qie-paper/bracket_reconciliation.py` | 110 | C1-ejecución/riesgo/seguridad | `a9c9b3ea2957` |
| `qie-paper/broker_preflight.py` | 68 | C1-ejecución/riesgo/seguridad | `1a0892eec3f8` |
| `qie-paper/chart_history.py` | 251 | C3-operación/soporte | `4e1fbd7f0456` |
| `qie-paper/config.py` | 106 | C1-ejecución/riesgo/seguridad | `75a68c14c5c2` |
| `qie-paper/dashboard.py` | 256 | C3-operación/soporte | `af60a4f29c74` |
| `qie-paper/dashboard_reads.py` | 85 | C3-operación/soporte | `e85ed6a7ced5` |
| `qie-paper/execution.py` | 157 | C1-ejecución/riesgo/seguridad | `d93459e4e46a` |
| `qie-paper/install-autostart.ps1` | 31 | C3-operación/soporte | `97d956d7ef8a` |
| `qie-paper/observability.py` | 165 | C3-operación/soporte | `ba5f02e57fb6` |
| `qie-paper/oms.py` | 739 | C1-ejecución/riesgo/seguridad | `9f167e88b3d4` |
| `qie-paper/operator_access.py` | 74 | C1-ejecución/riesgo/seguridad | `7bb7ca44897c` |
| `qie-paper/operator_cli.py` | 448 | C3-operación/soporte | `303628642ce9` |
| `qie-paper/paper_observation.py` | 112 | C3-operación/soporte | `2bef566eb8e2` |
| `qie-paper/paper_orchestrator.py` | 185 | C3-operación/soporte | `f66c7d010176` |
| `qie-paper/paper_private.py` | 110 | C1-ejecución/riesgo/seguridad | `a1ab9ed5c756` |
| `qie-paper/performance.py` | 217 | C3-operación/soporte | `8b8cfe97e2d9` |
| `qie-paper/preflight.py` | 220 | C1-ejecución/riesgo/seguridad | `990980b24844` |
| `qie-paper/process_lock.py` | 73 | C3-operación/soporte | `aee704384e4b` |
| `qie-paper/read_only_validation.py` | 108 | C3-operación/soporte | `2591904a7f91` |
| `qie-paper/readiness.py` | 56 | C1-ejecución/riesgo/seguridad | `04a95554a078` |
| `qie-paper/readiness_registry.py` | 167 | C1-ejecución/riesgo/seguridad | `d6f4905ef047` |
| `qie-paper/recommendation.py` | 269 | C1-ejecución/riesgo/seguridad | `461af623af51` |
| `qie-paper/recovery.py` | 40 | C1-ejecución/riesgo/seguridad | `ccd6f782d54b` |
| `qie-paper/research_supervisor.py` | 427 | C3-operación/soporte | `5fae8d756dc8` |
| `qie-paper/reservations.py` | 218 | C1-ejecución/riesgo/seguridad | `aac7e458e061` |
| `qie-paper/risk_ledger.py` | 185 | C1-ejecución/riesgo/seguridad | `d17d09c5e396` |
| `qie-paper/runtime.py` | 161 | C3-operación/soporte | `fe6ad82d7e56` |
| `qie-paper/secret_store.py` | 136 | C1-ejecución/riesgo/seguridad | `d0399a4f2aff` |
| `qie-paper/snapshots.py` | 153 | C1-ejecución/riesgo/seguridad | `bfd294b3c7d4` |
| `qie-paper/start-local.ps1` | 31 | C3-operación/soporte | `8bbcc936af51` |
| `qie-paper/stop-local.ps1` | 14 | C3-operación/soporte | `ca38fda34737` |
| `qie-paper/stream_health.py` | 261 | C3-operación/soporte | `82355668bbd2` |
| `qie-paper/stream_runtime.py` | 132 | C3-operación/soporte | `6528654ca046` |
| `qie-paper/stream_service.py` | 159 | C3-operación/soporte | `c4e41cf80d85` |
| `qie-paper/stream_supervisor.py` | 134 | C3-operación/soporte | `ac40f22ee016` |
| `qie-paper/trade_updates.py` | 128 | C1-ejecución/riesgo/seguridad | `c7d5e7bc3ce1` |
| `qie-research/alpaca_adapter.py` | 216 | C2-evidencia cuantitativa/datos | `8d58c59b1ea3` |
| `qie-research/alpaca_calendar.py` | 83 | C2-evidencia cuantitativa/datos | `6468144c7c21` |
| `qie-research/alpaca_dataset.py` | 222 | C2-evidencia cuantitativa/datos | `7ac68efa53d8` |
| `qie-research/alpaca_fetch.py` | 99 | C2-evidencia cuantitativa/datos | `3d0ed9510364` |
| `qie-research/alpaca_minute.py` | 56 | C2-evidencia cuantitativa/datos | `7a0aad9987d6` |
| `qie-research/artifact_io.py` | 72 | C3-operación/soporte | `63ba2afb4d7b` |
| `qie-research/availability_collector.py` | 78 | C2-evidencia cuantitativa/datos | `33cce4960fc9` |
| `qie-research/availability_probe.py` | 231 | C2-evidencia cuantitativa/datos | `ffa1a473235f` |
| `qie-research/availability_store.py` | 71 | C2-evidencia cuantitativa/datos | `466a16360ba4` |
| `qie-research/backtest.py` | 390 | C2-evidencia cuantitativa/datos | `e46e5ce328fc` |
| `qie-research/bootstrap.py` | 221 | C2-evidencia cuantitativa/datos | `65858cafa53b` |
| `qie-research/certification.py` | 273 | C2-evidencia cuantitativa/datos | `03bdb6d49471` |
| `qie-research/code_provenance.py` | 46 | C3-operación/soporte | `06df84ad8ac2` |
| `qie-research/dataset_store.py` | 163 | C2-evidencia cuantitativa/datos | `22dad2bdd3b1` |
| `qie-research/ecb_fx.py` | 123 | C2-evidencia cuantitativa/datos | `4d26a9ffa235` |
| `qie-research/experiment_registry.py` | 300 | C2-evidencia cuantitativa/datos | `71e094a5f461` |
| `qie-research/features.py` | 241 | C2-evidencia cuantitativa/datos | `c22e22eabfac` |
| `qie-research/market_clock.py` | 272 | C2-evidencia cuantitativa/datos | `9766b4bb5c25` |
| `qie-research/operator_cli.py` | 589 | C3-operación/soporte | `ae2ce2e128b2` |
| `qie-research/point_in_time.py` | 362 | C2-evidencia cuantitativa/datos | `0afd02d00240` |
| `qie-research/policy.py` | 186 | C2-evidencia cuantitativa/datos | `f0be6f348bd0` |
| `qie-research/quant_metrics.py` | 121 | C2-evidencia cuantitativa/datos | `5b43adeb3ab6` |
| `qie-research/quant_orchestrator.py` | 133 | C2-evidencia cuantitativa/datos | `ccf6dc1c6cda` |
| `qie-research/regime.py` | 264 | C2-evidencia cuantitativa/datos | `858f2d163ffb` |
| `qie-research/replay_pipeline.py` | 289 | C2-evidencia cuantitativa/datos | `091e6391d58d` |
| `qie-research/sizing.py` | 250 | C2-evidencia cuantitativa/datos | `700cc52e1f52` |
| `qie-research/strategies.py` | 384 | C2-evidencia cuantitativa/datos | `7e8256eb782c` |
| `qie-research/universe.py` | 128 | C2-evidencia cuantitativa/datos | `8d3774a4a7a0` |
| `qie-research/validation.py` | 198 | C2-evidencia cuantitativa/datos | `00946745c5b3` |
| `requirements-paper.txt` | 1 | C4-meta | `a2cc5dec145e` |
| `tests/_load.py` | 15 | T-pruebas | `c931d234dc08` |
| `tests/fixtures/trader-alerts/stooq-AAPL.csv` | 2 | T-pruebas | `c0393048ea23` |
| `tests/fixtures/trader-alerts/stooq-ZZZZ.csv` | 2 | T-pruebas | `c4cdaa04b1e6` |
| `tests/fixtures/trader-alerts/yahoo-AAPL.json` | 1 | T-pruebas | `f39185b4c868` |
| `tests/fixtures/trader-alerts/yahoo-AXP.json` | 1 | T-pruebas | `c3ba28e353a1` |
| `tests/fixtures/trader-alerts/yahoo-BAC.json` | 1 | T-pruebas | `ab1a5ca1732d` |
| `tests/fixtures/trader-alerts/yahoo-GOOGL.json` | 1 | T-pruebas | `506b6c7a25e1` |
| `tests/fixtures/trader-alerts/yahoo-KO.json` | 1 | T-pruebas | `d6658491d812` |
| `tests/fixtures/trader-alerts/yahoo-TSLA.json` | 1 | T-pruebas | `fc02d4e7c971` |
| `tests/fixtures/trader-alerts/yahoo-ZZZZ.json` | 1 | T-pruebas | `0b1719acff02` |
| `tests/fixtures/trader-analyst/000032019326000018/index.json` | 1 | T-pruebas | `11f2b1e98e28` |
| `tests/fixtures/trader-analyst/company_tickers.json` | 17 | T-pruebas | `2b6b1639f024` |
| `tests/fixtures/trader-analyst/companyfacts-CIK0000021344.json` | 1 | T-pruebas | `2bef9ad2c9fe` |
| `tests/fixtures/trader-analyst/companyfacts-CIK0000320193.json` | 1 | T-pruebas | `d435cab78014` |
| `tests/fixtures/trader-analyst/submissions-CIK0000021344.json` | 352 | T-pruebas | `24827eefcb27` |
| `tests/fixtures/trader-analyst/submissions-CIK0000320193.json` | 512 | T-pruebas | `5ce41258b8cc` |
| `tests/fixtures/trader-budget/berkshire-q2-2026-top5.json` | 48 | T-pruebas | `4f06c4ca8359` |
| `tests/fixtures/trader-budget/plan-tsla.json` | 21 | T-pruebas | `e8e64005a816` |
| `tests/fixtures/trader-entry/DEMO-1m-synthetic.json` | 1 | T-pruebas | `e91faf77914f` |
| `tests/fixtures/trader-entry/TSLA-2026-10-19-5m.json` | 1 | T-pruebas | `eea729d62b01` |
| `tests/fixtures/trader-news/chart-TSLA.json` | 1 | T-pruebas | `a68a2ff6b3e0` |
| `tests/fixtures/trader-news/company_tickers.json` | 37 | T-pruebas | `a45a04c58ed9` |
| `tests/fixtures/trader-news/sec-8-K-0000021344.xml` | 106 | T-pruebas | `e18b93101a96` |
| `tests/fixtures/trader-news/sec-8-K-0000320193.xml` | 121 | T-pruebas | `3d8220e7b730` |
| `tests/fixtures/trader-news/yahoo-AAPL.xml` | 60 | T-pruebas | `54f88895c7ab` |
| `tests/fixtures/trader-news/yahoo-KO.xml` | 46 | T-pruebas | `4bca325a5581` |
| `tests/fixtures/trader-news/yahoo-TSLA.xml` | 144 | T-pruebas | `ba3f006801cf` |
| `tests/fixtures/trader-pelosi/2026FD.zip` | 3 | T-pruebas | `43f0c4d0c042` |
| `tests/fixtures/trader-pelosi/ptr-20033725-excerpt.txt` | 58 | T-pruebas | `e15c9a431f3b` |
| `tests/fixtures/trader-pelosi/ptr-20035143.txt` | 73 | T-pruebas | `299a7230658b` |
| `tests/fixtures/trader-pelosi/ptr-20035562-excerpt.txt` | 85 | T-pruebas | `98c8273b8858` |
| `tests/fixtures/trader-pelosi/ptr-20035590.txt` | 48 | T-pruebas | `4490bcd03fc0` |
| `tests/fixtures/trader-risk/orders-reel.json` | 41 | T-pruebas | `c4d3477fceb6` |
| `tests/fixtures/trader-risk/orders-tsla.json` | 31 | T-pruebas | `a3622c387eb5` |
| `tests/fixtures/trader-scanner/TSLA-5m-live-2026-10-20-1001.json` | 1 | T-pruebas | `c55abecb66ad` |
| `tests/fixtures/trader-scanner/daily-spark-2026-10-19.json` | 1 | T-pruebas | `6dec7911e095` |
| `tests/fixtures/trader-scanner/spark-3mo-live-2026-10-20.json` | 1 | T-pruebas | `3a9d08c97954` |
| `tests/fixtures/trader-scanner/spark-5m-live-2026-10-20-1001.json` | 1 | T-pruebas | `993d1ea552bc` |
| `tests/fixtures/trader-scanner/symdir/nasdaqlisted.txt` | 20 | T-pruebas | `af34364e0852` |
| `tests/fixtures/trader-scanner/symdir/otherlisted.txt` | 20 | T-pruebas | `d8703cf6f60e` |
| `tests/fixtures/trader-scanner/wall5m-2026-10-19.json.gz` | 251 | T-pruebas | `067ab8eddfdd` |
| `tests/fixtures/trader-timemachine/TSLA-60d5m.json.gz` | 372 | T-pruebas | `b326efd64aa8` |
| `tests/reservation_store_contract.py` | 107 | T-pruebas | `227fb2d3d168` |
| `tests/test_alerts.py` | 462 | T-pruebas | `9f5ba5b47eb6` |
| `tests/test_analyst.py` | 163 | T-pruebas | `80a5a5cc52de` |
| `tests/test_broker.py` | 329 | T-pruebas | `76407928cefe` |
| `tests/test_budget.py` | 374 | T-pruebas | `a515ada89894` |
| `tests/test_entry.py` | 605 | T-pruebas | `3c771529089a` |
| `tests/test_exit.py` | 290 | T-pruebas | `974f14de9ea5` |
| `tests/test_gateway.py` | 121 | T-pruebas | `fbc8b9d40d29` |
| `tests/test_news.py` | 208 | T-pruebas | `a2ad533a06a9` |
| `tests/test_pelosi.py` | 200 | T-pruebas | `a18c67278ac4` |
| `tests/test_point_in_time.py` | 162 | T-pruebas | `f92278b450c8` |
| `tests/test_qie_alpaca_adapter.py` | 70 | T-pruebas | `0dc01b6a0470` |
| `tests/test_qie_alpaca_calendar.py` | 45 | T-pruebas | `ae9fb403e70f` |
| `tests/test_qie_alpaca_client.py` | 84 | T-pruebas | `d29047c01184` |
| `tests/test_qie_alpaca_dataset.py` | 64 | T-pruebas | `f1eed434a4fa` |
| `tests/test_qie_alpaca_fetch_store.py` | 83 | T-pruebas | `470ed00cea7c` |
| `tests/test_qie_alpaca_minute.py` | 46 | T-pruebas | `af715e8e898a` |
| `tests/test_qie_alpaca_stream.py` | 50 | T-pruebas | `fa9cb4099e49` |
| `tests/test_qie_availability_collector.py` | 71 | T-pruebas | `04f42e9435a7` |
| `tests/test_qie_availability_probe.py` | 87 | T-pruebas | `ec5c22f218d3` |
| `tests/test_qie_availability_store.py` | 33 | T-pruebas | `f18bb6f66daf` |
| `tests/test_qie_backtest.py` | 170 | T-pruebas | `fb5f11bca7a9` |
| `tests/test_qie_bootstrap.py` | 77 | T-pruebas | `2d392ea7909a` |
| `tests/test_qie_bracket_reconciliation.py` | 77 | T-pruebas | `098dbb54e00a` |
| `tests/test_qie_broker_preflight.py` | 68 | T-pruebas | `bf9d9fed23fe` |
| `tests/test_qie_certification.py` | 119 | T-pruebas | `336158ae3ef1` |
| `tests/test_qie_chart_history.py` | 95 | T-pruebas | `a158ab4d13f4` |
| `tests/test_qie_dashboard.py` | 183 | T-pruebas | `45890c41c9e6` |
| `tests/test_qie_dashboard_reads.py` | 73 | T-pruebas | `6d4488c639b7` |
| `tests/test_qie_ecb_fx.py` | 32 | T-pruebas | `b96e8739e799` |
| `tests/test_qie_experiment_registry.py` | 112 | T-pruebas | `596aa37edec7` |
| `tests/test_qie_features.py` | 84 | T-pruebas | `37dc9b7118b9` |
| `tests/test_qie_first_paper_shadow.py` | 123 | T-pruebas | `dd04158dbc3e` |
| `tests/test_qie_market_clock.py` | 101 | T-pruebas | `0341764f140b` |
| `tests/test_qie_operator_dashboard.py` | 74 | T-pruebas | `8dabafb41c6a` |
| `tests/test_qie_paper_config.py` | 40 | T-pruebas | `f9495c775194` |
| `tests/test_qie_paper_execution.py` | 231 | T-pruebas | `5c0940f86727` |
| `tests/test_qie_paper_observability.py` | 52 | T-pruebas | `8351ed213a81` |
| `tests/test_qie_paper_observation.py` | 78 | T-pruebas | `ad8345d5133e` |
| `tests/test_qie_paper_oms.py` | 138 | T-pruebas | `12e42f06b7b7` |
| `tests/test_qie_paper_orchestrator.py` | 93 | T-pruebas | `f7f164f719b9` |
| `tests/test_qie_paper_performance.py` | 61 | T-pruebas | `4b9cfa9d8cbf` |
| `tests/test_qie_paper_preflight.py` | 68 | T-pruebas | `a8d1fbe037af` |
| `tests/test_qie_paper_readiness.py` | 31 | T-pruebas | `a650baebc7f8` |
| `tests/test_qie_paper_reservations.py` | 75 | T-pruebas | `0c386dfff911` |
| `tests/test_qie_paper_snapshots.py` | 47 | T-pruebas | `d3fa8893671a` |
| `tests/test_qie_policy.py` | 71 | T-pruebas | `6da78b39447d` |
| `tests/test_qie_private_panel.py` | 86 | T-pruebas | `c27597c5253c` |
| `tests/test_qie_process_lock.py` | 35 | T-pruebas | `beb504a9ddc3` |
| `tests/test_qie_quant_orchestrator.py` | 81 | T-pruebas | `291e77797d21` |
| `tests/test_qie_read_only_validation.py` | 56 | T-pruebas | `6c134b24c5cc` |
| `tests/test_qie_readiness_registry.py` | 60 | T-pruebas | `d0c6f54ceb1e` |
| `tests/test_qie_recommendation.py` | 72 | T-pruebas | `5e8f28ae7cf2` |
| `tests/test_qie_recovery.py` | 80 | T-pruebas | `9d1adada91bf` |
| `tests/test_qie_regime.py` | 107 | T-pruebas | `3cec75c7aa4e` |
| `tests/test_qie_replay_pipeline.py` | 90 | T-pruebas | `5e41edc3a3cd` |
| `tests/test_qie_research_operator.py` | 85 | T-pruebas | `c7c2ad758a86` |
| `tests/test_qie_research_supervisor.py` | 219 | T-pruebas | `24384c842444` |
| `tests/test_qie_risk_ledger.py` | 43 | T-pruebas | `049dbd648f79` |
| `tests/test_qie_runtime.py` | 122 | T-pruebas | `a80fb5b0c9e6` |
| `tests/test_qie_secret_store.py` | 54 | T-pruebas | `298ea0f875a6` |
| `tests/test_qie_sizing.py` | 136 | T-pruebas | `4762125ad905` |
| `tests/test_qie_strategies.py` | 136 | T-pruebas | `7560053ac2ac` |
| `tests/test_qie_stream_health.py` | 67 | T-pruebas | `c8b0fe05df7e` |
| `tests/test_qie_stream_runtime.py` | 109 | T-pruebas | `0a14ae573d8f` |
| `tests/test_qie_stream_service.py` | 109 | T-pruebas | `35169beb05b5` |
| `tests/test_qie_stream_supervisor.py` | 45 | T-pruebas | `f8c7de26ef71` |
| `tests/test_qie_trade_updates.py` | 104 | T-pruebas | `db0ebc337687` |
| `tests/test_qie_universe.py` | 48 | T-pruebas | `15ed204c73f8` |
| `tests/test_qie_validation.py` | 76 | T-pruebas | `7eec4bd8d27e` |
| `tests/test_repo.py` | 142 | T-pruebas | `00d2e1f011ab` |
| `tests/test_reservations.py` | 431 | T-pruebas | `e7cd6e81a929` |
| `tests/test_risk.py` | 582 | T-pruebas | `865e29488ede` |
| `tests/test_scanner.py` | 646 | T-pruebas | `9f00f72d9b5b` |
| `tests/test_timemachine.py` | 614 | T-pruebas | `5d1fc4948036` |
| `trader-alerts/SKILL.md` | 160 | C3-heredado | `48ba7c580fc6` |
| `trader-alerts/alerts.example.json` | 9 | C3-heredado | `438a863a0283` |
| `trader-alerts/alerts.py` | 788 | C3-heredado | `7169313348e2` |
| `trader-analyst/SKILL.md` | 123 | C3-heredado | `884edfcfcfe0` |
| `trader-analyst/facts.py` | 548 | C3-heredado | `6cd7e24588e7` |
| `trader-analyst/metrics.example.json` | 85 | C3-heredado | `e7929dd849a0` |
| `trader-broker/SKILL.md` | 212 | C1-ejecución/riesgo/seguridad | `d1a34683814c` |
| `trader-broker/claude_desktop_config.example.json` | 14 | C1-ejecución/riesgo/seguridad | `012ccc622a02` |
| `trader-broker/ticket.py` | 734 | C1-ejecución/riesgo/seguridad | `eaf8d44875a1` |
| `trader-budget/SKILL.md` | 166 | C3-heredado | `ce404e787701` |
| `trader-budget/config.example.json` | 25 | C3-heredado | `a889c0283ab2` |
| `trader-budget/size.py` | 881 | C3-heredado | `2dcb2ef604a9` |
| `trader-budget/targets.example.json` | 11 | C3-heredado | `901df8a605f7` |
| `trader-entry/SKILL.md` | 144 | C3-heredado | `e61e10c70391` |
| `trader-entry/entry.py` | 967 | C3-heredado | `9f722eaf27d5` |
| `trader-exit/SKILL.md` | 132 | C3-heredado | `4bccdfff09c8` |
| `trader-exit/exit.py` | 735 | C3-heredado | `8183a2cc5c71` |
| `trader-news/SKILL.md` | 104 | C3-heredado | `6a26283452c1` |
| `trader-news/news.py` | 546 | C3-heredado | `bf9e12a9c596` |
| `trader-pelosi/SKILL.md` | 158 | C3-heredado | `960f2fb1c2a1` |
| `trader-pelosi/ptr.py` | 566 | C3-heredado | `b325c8b56a95` |
| `trader-risk/SKILL.md` | 173 | C1-ejecución/riesgo/seguridad | `c225436d7075` |
| `trader-risk/check.py` | 862 | C1-ejecución/riesgo/seguridad | `166a3192d78c` |
| `trader-risk/gateway.py` | 190 | C1-ejecución/riesgo/seguridad | `2fc3c5a7d34e` |
| `trader-risk/reservations.py` | 985 | C1-ejecución/riesgo/seguridad | `0014ac78f389` |
| `trader-scanner/SKILL.md` | 203 | C3-heredado | `8db022339f3d` |
| `trader-scanner/scan.py` | 1083 | C3-heredado | `2cc0d99a4f21` |
| `trader-timemachine/SKILL.md` | 168 | C2-evidencia cuantitativa/datos | `394e025b2584` |
| `trader-timemachine/timemachine.py` | 956 | C2-evidencia cuantitativa/datos | `5e73d566c78e` |