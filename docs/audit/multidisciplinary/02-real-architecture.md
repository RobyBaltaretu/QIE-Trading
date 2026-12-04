# 02 — Arquitectura real de QIE

> Elaborado por E07 a partir del código en `0c8ad5b` y contrastado por el comité en la Fase 6 (`14-cross-expert-review.md`). El coordinador verificó de forma independiente los puntos de ruptura del flujo: gateway no invocado (C02), `record_settlement` sin llamadores (C04), envío sin punto de entrada (QIE-AUD-404), horizonte del replay (C01) y lock compartido entre panel y kill switch (C09). E02, E04, E05 y E06 coinciden en que no existe cadena en vivo (C12). Evidencia: `scripts/E07_structure.py` (grafo AST de inyección `modules["x"]`), lectura de los CLI y hallazgos QIE-AUD-700…715.

## 1. Vista de módulos y puntos de entrada

```mermaid
flowchart LR
  subgraph EP[Puntos de entrada]
    PCLI["qie-paper/operator_cli.py<br/>credentials-*, stream-observe, paper-dry-run,<br/>status, research-status, dashboard,<br/>kill-switch, recover, cancel-unfilled"]
    RCLI["qie-research/operator_cli.py<br/>fetch-historical-*, fetch-ecb-fx, fetch-calendar,<br/>availability-*, pipeline-generate-batch,<br/>quant-evaluate-batch"]
    PS1["start-local.ps1 / install-autostart.ps1"]
    TCLI["11 CLI trader-* + .claude-plugin (day-trader-skill)"]
  end
  PS1 --> PCLI
  subgraph RES[qie-research]
    ADP[alpaca_adapter/fetch/dataset] --> DS[dataset_store]
    AV[availability_*] 
    CAL[alpaca_calendar/market_clock]
    FX[ecb_fx]
    RP[replay_pipeline] --> FE[features] & PIT[point_in_time] & RG[regime] & ST[strategies] & BT[backtest]
    QO[quant_orchestrator] --> BS[bootstrap] & VAL[validation] & CERT[certification] & ER[experiment_registry] & QM[quant_metrics]
    SZ[sizing]; POL[policy]; UNI[universe]:::dead
  end
  subgraph PAP[qie-paper]
    RT[runtime] ; DB[dashboard/dashboard_reads]
    RSUP[research_supervisor] --> SS[stream_service] --> STR[alpaca_stream/stream_runtime/stream_health/trade_updates]
    POBS[paper_observation] ; CH[chart_history]
    PO[paper_orchestrator] --> REC[recommendation] & RESV[reservations] & BPF[broker_preflight] & EX[execution]
    EX --> OMS[oms] & CL[alpaca_client]
    RCV[recovery] --> EX
    RL[risk_ledger]; OBS[observability]; PERF[performance]; RR[readiness_registry]; LOCK[process_lock]
    RDY[readiness]:::dead
  end
  subgraph LEG[trader-* heredado]
    GW[trader-risk/gateway]:::dead ; TRES[trader-risk/reservations]:::dead ; BRK[trader-broker → Alpaca MCP]
  end
  RCLI --> ADP & AV & CAL & FX & RP & QO & RR
  PCLI --> RT & DB & RSUP & POBS & CH & PO & RCV & RL & RR & LOCK & SZ & POL
  TCLI --> BRK
  classDef dead fill:#eee,stroke:#999,stroke-dasharray: 4 4;
```

Notas: ningún módulo importa a otro; las flechas son dependencias inyectadas por los CLI mediante el diccionario `modules`. Los nodos punteados no son alcanzables desde ningún punto de entrada productivo. `trader-*` no tiene ninguna dependencia con `qie-*` en ningún sentido.

## 2. Grafo de inyección real (extraído por AST)

| Módulo consumidor | Claves `modules[...]` usadas |
|---|---|
| paper_orchestrator | sizing, recommendation, reservations, broker_preflight, alpaca_client, snapshots, preflight, oms, execution |
| research_supervisor | readiness_registry, artifact_io, market_clock, secret_store, config, alpaca_client, alpaca_calendar, ecb_fx, availability_store/probe/collector, alpaca_fetch, alpaca_adapter, stream_health, stream_service |
| stream_service | alpaca_fetch, alpaca_minute, alpaca_stream, oms, stream_health, stream_runtime, stream_supervisor, trade_updates |
| recovery | oms, execution, alpaca_client, bracket_reconciliation |
| replay_pipeline | alpaca_dataset, features, point_in_time, regime, strategies, backtest, bootstrap, quant_metrics |
| quant_orchestrator | bootstrap, validation, certification, experiment_registry, quant_metrics |

Ambos CLI proporcionan todas las claves requeridas (verificado). Cargados por ambos CLI como instancias separadas: alpaca_adapter, alpaca_calendar, alpaca_client, alpaca_fetch, artifact_io, availability_*, config, ecb_fx, market_clock, policy, readiness_registry, secret_store.

## 3. Flujo de datos real

```mermaid
flowchart TB
  subgraph OFF[Investigación offline — qie-research CLI]
    A1[Alpaca REST 5Min IEX] --> A2[dataset_store bundle + manifest]
    AV1[availability-watch / supervisor] --> AV2[(availability-observations.sqlite3)] --> AV3[evidencia EMPIRICALLY_VERIFIED]
    AV3 --> A2
    A2 -->|readiness DATASET| R[(readiness.sqlite3)]
    U[JSON manual: universo + catalizadores] --> P1
    A2 --> P1[pipeline-generate-batch: replay_pipeline]
    P1 --> QB[[quant-batch JSON editable]]
    QB --> Q1[quant-evaluate-batch: walk-forward, bootstrap, certificación]
    Q1 --> ER[(experiments.sqlite3)]
    Q1 -->|readiness QUANT_GATE| R
  end
  subgraph LIVE[Proceso dashboard — qie-paper]
    S1[Alpaca WebSocket 1Min] --> S2[(stream-health.sqlite3: barras + salud)]
    S2 -.->|NINGÚN consumidor de señal| X((∅))
    G1[GET cuenta/posiciones/órdenes] --> G2[paper-observation.json]
    FX1[BCE] -->|readiness FX| R
    CAL1[Calendario Alpaca] -->|readiness CALENDAR| R
  end
  subgraph DRY[paper-dry-run — CLI]
    J[[--proposal JSON manual]] --> D1[Proposal]
    R --> D1
    D1 --> D2[sizing.size_long] --> D3[recommendation.build_card + release] --> D4[reserva en copia :memory:]
    D4 --> D5[broker_preflight GET] --> D6[permiso autogenerado] --> D7[preview POST sin enviar]
  end
```

## 4. Ciclo de vida de una recomendación: intención vs implementación

| # | Etapa (ADR-0001 / mandato) | Implementación real | Estado |
|---|---|---|---|
| 1 | Market Data Engine | Histórico 5Min (`alpaca_adapter/fetch/dataset`, `dataset_store`) y stream 1Min (`stream_service`) | Existe; dos timeframes distintos para investigación y vivo |
| 2 | Feature Engine | `features.py`, solo invocado por `replay_pipeline` | Solo offline |
| 3 | Regime Engine | `regime.py`, solo desde `replay_pipeline`; outcomes etiquetados `"ALL"` | Solo offline; certificación no condicionada a régimen |
| 4 | Strategy Engine | `strategies.py` (ORB, VWAP pullback, mean reversion), solo desde `replay_pipeline` | Solo offline |
| 5 | Evidence & Expectancy | `quant_orchestrator` + `bootstrap/validation/certification`; entrada = JSON editable | Existe; cadena de custodia rota (QIE-AUD-709) |
| 6 | Portfolio & Sizing | `sizing.size_long` con exposición abierta pasada como 0 por el CLI; sin módulo de portafolio | Parcial |
| 7 | Risk Gateway | `qie-paper/reservations` (riesgo/gross agregados) + `risk_ledger`; `trader-risk/gateway.py` no conectado | Parcial; sin spread/quote stale/halt en la ruta paper |
| 8 | Recommendation | `recommendation.build_card` desde `Proposal` manual | Existe sin productor automático |
| 9 | Autorización | `oms.create_owner_permit`; en dry-run el CLI genera la frase de autorización; `owner_authorized` cableado a True en el panel | No implementada como interacción |
| 10 | Paper OMS | `execution.submit_once` / `paper_orchestrator.execute` | Código existe, **sin punto de entrada** |
| 11 | Reconciliación | `recovery.reconcile_all` (comando `recover`) | Existe; no ve reservas BOUND huérfanas |
| 12 | Registro de resultados / 60 sesiones | `performance.record_*` | Sin productor |

```mermaid
sequenceDiagram
  participant Op as Operador
  participant CLI as paper operator_cli
  participant RR as readiness
  participant ORC as paper_orchestrator
  participant RES as reservations(:memory:)
  participant BRK as Alpaca (GET)
  Op->>CLI: paper-dry-run --proposal propuesta.json (escrita a mano)
  CLI->>RR: FX, CALENDAR, QUANT_GATE=PASS, DATASET
  CLI->>CLI: stream HEALTHY para el símbolo
  CLI->>ORC: prepare(Proposal, SizingRequest con exposición=0)
  ORC->>RES: reserve (copia en memoria del ledger)
  CLI->>ORC: dry_run(... "AUTORIZO PAPER QIE <hash>")
  ORC->>BRK: preflight solo GET
  ORC-->>CLI: preview del POST (no enviado)
  Note over CLI,ORC: execute()/submit_once: sin comando que los invoque
```

## 5. Diferencias principales entre intención documentada e implementación

1. ADR-0001 define un flujo lineal conectado; el código implementa las etapas como bibliotecas y solo conecta 1→5 offline y 6→9 en dry-run con entrada manual (QIE-AUD-700).
2. ADR-0001: “Risk Gateway obligatorio”; el gateway con controles de cotización no está en la ruta (QIE-AUD-706).
3. ADR-0002 (backend de reservas aprobado) describe `SQLiteReservationStore` de `trader-risk`; la ruta paper usa otro almacén más simple.
4. “Append-only event store” transversal: hay 6 cadenas hash independientes en ficheros separados, sin transacción común (QIE-AUD-708) y una de ellas corrompible por concurrencia (QIE-AUD-701).
5. Universo ≤25 con evidencia: implementado en `universe.py` pero no conectado; el supervisor observa 5 símbolos literales (QIE-AUD-710).
6. El repositorio sigue empaquetado y documentado como `day-trader-skill`, con un ejecutor de órdenes paralelo (QIE-AUD-705).

## 6. Persistencia en disco (`%LOCALAPPDATA%\QIE`)

`runtime/`: oms, reservations, risk, audit, performance, readiness, stream-health, experiments (.sqlite3, WAL), research-supervisor.json, availability-collector.json, paper-observation.json, chart-history.json, dashboard-http-errors.jsonl, qie-paper.lock, qie-stream.lock. `evidence/`: artefactos content-addressed (calendar, fx, code, quant-config, quant-batch, quant-report, paper-dry-run, stream-observation), availability-observations.sqlite3. `datasets/`: bundles con manifest y páginas crudas.


## Contraste con la intención documentada (comité)

| Etapa de ADR-0001 | ¿Existe? | ¿Conectada? | Referencia |
|---|---|---|---|
| Market Data Engine y reloj/calendario | Sí (histórico y stream) | Parcial: el stream muere con minutos IEX vacíos | C11 / QIE-AUD-500 |
| Feature Engine | Sí, solo en el replay | No en vivo | C12 / QIE-AUD-700 |
| Análisis cualitativo asíncrono | **No** | — | QIE-AUD-806 |
| Regime Engine | Sí, solo en el replay | No en vivo; mide volatilidad | C16 |
| Strategy Engine | Sí, solo en el replay | No en vivo; la propuesta paper es un JSON manual | C12 / QIE-AUD-204 |
| Evidence & Expectancy (certificación) | Sí | Lee resultados de un JSON editable | C14 / QIE-AUD-709 |
| Portfolio & Sizing | Sí | Sí, con exposiciones fijadas a 0 en el CLI | QIE-AUD-612 |
| Risk Gateway obligatorio | Sí (`trader-risk/gateway.py`) | **No**: literal `PASS_RESEARCH` | C02 / QIE-AUD-600 |
| Recommendation + autorización | Sí | La autorización no autentica | C08 |
| Paper OMS | Sí | El envío no tiene punto de entrada | QIE-AUD-404 |
| Reconciliación | Sí (manual, comando `recover`) | No es automática; liquidación al ledger ausente | C04, C10 |
| Ruta paralela no documentada | Plugin heredado LLM→Alpaca MCP | Activa e instalable | C06 |
