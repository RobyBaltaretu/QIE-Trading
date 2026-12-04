# 07 — Datos de mercado y fuentes de información (Experto 05)

Auditor: EXPERTO 05 — Market Data Engineer e investigador de fuentes financieras.
Baseline: `main` @ `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7`. Fecha: 2026-12-03.
Rango de IDs: QIE-AUD-500 a 599. Fragmentos: `_work/*-E05.json`, `_work/summary-E05.md`.

## 1. Veredicto

**La capa de datos de QIE es rigurosa en el formato y débil en el contenido.** La ingesta Alpaca IEX es
excepcionalmente cuidadosa con la procedencia (hash de petición y respuesta, URL canónica, bytes crudos
guardados, reconstrucción determinista), con los duplicados, con el orden, con la geometría OHLC y con
el calendario (DST y medias sesiones correctos). Pero:

1. **El stream en tiempo real no está preparado para la naturaleza dispersa del feed IEX** (QIE-AUD-500, P1,
   reproducido): un solo minuto sin operaciones en IEX, que Alpaca no emite como barra por diseño, abre un
   hueco que nunca se puede reparar, deja la salud del stream en `DEGRADED` permanente y, tras cinco barras
   posteriores del símbolo, detiene el servicio de stream.
2. **Las fuentes que el propio sistema exige para operar no existen** (QIE-AUD-501, P1): toda estrategia
   devuelve `NO_TRADE` si el estado de catalizador es `UNKNOWN`, y la evidencia de catalizadores (y de
   liquidez del universo) entra como JSON manual sin adaptador, sin verificación del hash contra ningún
   artefacto y sin garantía point-in-time.
3. **IEX representa ~2,5 % del volumen** (Alpaca, nivel A): volumen relativo, VWAP y liquidez calculados
   sobre IEX no son equivalentes a los consolidados (QIE-AUD-507). Ninguna estrategia que dependa de
   spread, volumen consolidado, cola o VWAP de mercado es certificable con IEX solo; la propia política
   del repositorio lo reconoce.

Nota de "Datos y fuentes de información": **4,5 / 10** (ver §10). Con las restricciones actuales (0 EUR,
IEX), las tres estrategias son **no certificables hoy**: no por falta de precios, sino por falta de una
fuente de catalizadores point-in-time y por el sesgo de representatividad IEX en sus features.

## 2. Alcance y método

- Lectura íntegra, línea a línea, de la partición primaria (lista y rangos en `_work/coverage-E05.json`):
  `qie-research/{alpaca_adapter, alpaca_calendar, alpaca_dataset, alpaca_fetch, alpaca_minute,
  availability_collector, availability_probe, availability_store, dataset_store, ecb_fx, market_clock}.py`,
  `qie-paper/{chart_history, stream_health, stream_runtime, stream_service, stream_supervisor}.py`,
  `trader-news/news.py`, `trader-pelosi/ptr.py`, la política `docs/research/free-data-and-alpaca-policy.md`
  y los cuatro contratos. Secundaria: `point_in_time.py`, `universe.py`. Lecturas de contexto (parciales):
  `replay_pipeline.py`, `operator_cli.py` (research y paper), `research_supervisor.py`, `policy.py`,
  `regime.py`, `strategies.py`, `features.py`, `readiness_registry.py`, `alpaca_stream.py`.
- Inventario de URLs/hosts con `grep` sobre todo el repositorio (excluido `docs/audit`).
- Script aislado `docs/audit/multidisciplinary/scripts/E05_data_checks.py` (datos sintéticos, sin red,
  temporales en `/tmp/qie-audit-E05/`).
- Tests existentes de mi ámbito: 19 ficheros, **89 passed, 8 subtests, 2,4 s**.
- Investigación externa con WebFetch/WebSearch, priorizando nivel A (Alpaca, SEC, BCE, BLS, FRED, Nasdaq
  Trader). No se contactó la API de Alpaca ni se usaron credenciales.

## 3. Inventario de fuentes

### 3.1 Hosts encontrados en el código

| Host / endpoint | Módulo(s) | ¿Usado por QIE? |
|---|---|---|
| `https://data.alpaca.markets/v2/stocks/bars` (5Min, IEX, raw) | alpaca_adapter, alpaca_fetch, chart_history (5Min y 1Day) | Sí (investigación, certificación, panel) |
| `https://data.alpaca.markets/v2/stocks/{sym}/bars` (1Min) | alpaca_minute | Sí (reparación de huecos del stream) |
| `wss://stream.data.alpaca.markets/v2/iex` (canal `bars`) | alpaca_stream, stream_runtime | Sí (paper) |
| `https://paper-api.alpaca.markets` `/v2/calendar` | alpaca_client → alpaca_calendar | Sí (calendario XNYS) |
| `wss://paper-api.alpaca.markets/stream` (trade_updates) | alpaca_stream | Sí (OMS; fuera de mi ámbito) |
| `https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml` | ecb_fx | Sí (EUR/USD) |
| `https://feeds.finance.yahoo.com/rss/2.0/headline` | trader-news | No (heredado) |
| `https://query{1,2}.finance.yahoo.com/v8/finance/chart` | trader-news, scanner, entry, exit, timemachine, alerts | No (heredado) |
| `https://www.sec.gov/cgi-bin/browse-edgar` (Atom 8-K), `/files/company_tickers.json` | trader-news, trader-analyst | No (heredado) |
| `https://data.sec.gov/api/xbrl/companyfacts`, `/submissions` | trader-analyst | No (heredado) |
| `https://disclosures-clerk.house.gov/public_disc/...` (índice ZIP y PDF PTR) | trader-pelosi | No (heredado) |
| `https://www.nasdaqtrader.com/dynamic/SymDir/` | trader-scanner | No (heredado) |
| `https://stooq.com/q/l/` | trader-alerts | No (heredado) |

Ningún módulo `qie-*` importa un módulo `trader-*` de datos (comprobado con `grep`); `qie-research/universe.py`
sólo se usa en tests. Las fuentes heredadas no influyen en decisiones QIE (y deberían declararse fuera de
alcance, QIE-AUD-508).

### 3.2 Tabla de fuentes (ficha técnica)

| Fuente | Datos | Cobertura | Latencia / frecuencia | Coste y límites | Licencia / términos | Fiabilidad | Historia | Temporalidad (evento vs disponibilidad) | Reproducible | Geografía | Alternativas gratuitas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Alpaca histórico IEX** (`/v2/stocks/bars`, feed=iex) | Barras OHLCV, n, vwap | Sólo operaciones ejecutadas en IEX (~2,5 % del volumen); sin barra si no hay operación | Barra calculada ~1 s tras el minuto y recalculada a los 30 s (Alpaca Learn); QIE mide empíricamente la primera aparición | Gratis (Basic); 200 llamadas/min; 10.000 puntos/página | Términos de Alpaca Market Data (no revisados en detalle; redistribución no autorizada asumida) | Alta en disponibilidad; representatividad baja | Desde 2016 | `t` = inicio del intervalo; QIE añade `available_at = fin + delay` medido (bueno) | Sí, gracias a bytes crudos + hashes; salvo `asof` implícito (QIE-AUD-509) | Cuenta Alpaca (residentes UE admitidos con restricciones de producto) | SIP histórico gratis con `end` ≥ 15 min (sólo investigación) |
| **Alpaca histórico SIP** (no usado) | Barras consolidadas | 100 % volumen | Sin suscripción, `end` ≥ 15 min | Gratis con retraso | Idem | Alta | Desde 2016 | Idem | Sí | Idem | — (es la alternativa a IEX para investigación) |
| **Alpaca stream IEX** (`bars`) | Barras 1 min | IEX | Emitidas justo después de cada minuto; `updatedBars` cada medio minuto si hay operaciones tardías (no suscrito) | Gratis; 30 símbolos | Idem | Media: huecos legítimos frecuentes | n/a | `received_at` registrado; sin `updatedBars` | Parcial (ledger hash-encadenado local) | Idem | Trades IEX propios; SIP en tiempo real es de pago |
| **Alpaca calendar** (`/v2/calendar`) | Sesiones open/close | XNYS | Bajo demanda (45 días) | Gratis | Alpaca | Alta | Desde 1970 aprox. (no verificado) | Calendario anunciado | Sí (hash de respuesta) | — | Calendario publicado por NYSE; librerías open-source de calendarios |
| **BCE eurofxref-hist.xml** | USD por EUR diario | Días hábiles TARGET | ~16:00 CET, concertación ~14:10-14:15 CET | Gratis | Publicado "para información"; uso transaccional desaconsejado | Muy alta | Desde 1999 | QIE: disponible 00:00 UTC del día siguiente (conservador); sin límite de antigüedad (QIE-AUD-504) | Sí (hash) | — | Tipo de cambio aplicado por el bróker si existiera |
| **SEC EDGAR** (heredado; propuesto para QIE) | Filings, 8-K items, XBRL | Emisores registrados en EE. UU. | Atom/JSON casi en tiempo real; `acceptanceDateTime` | Gratis; 10 req/s; User-Agent con contacto | Dominio público con fair-access | Muy alta | Décadas | Sello de aceptación ≈ momento de conocimiento | Sí | — | — |
| **Yahoo Finance** (heredado) | RSS titulares, chart 5 min | Amplia | Sin SLA; puede retrasarse | "Gratis" sin API oficial | Términos prohíben acceso automatizado y uso comercial | Baja/variable | RSS sin historia; chart ~60 días a 5 min | `pubDate` sin hora de recepción | No | — | Alpaca News (Benzinga), EDGAR |
| **House Clerk PTR** (heredado) | Operaciones de congresistas | Cámara de Representantes | Hasta 45 días tras la operación; fecha de presentación sin hora | Gratis | Pública | Media (PDF, parsing frágil) | Por año | Sólo fecha: no sirve para intradía | Parcial | — | — |
| **Nasdaq Trader SymDir** (heredado; propuesto para universo) | Listados Nasdaq/otros, ETF, test issue, estado financiero | Bolsas EE. UU. | Actualizado varias veces al día; "File Creation Time" | Gratis | Nasdaq | Alta | No documenta versiones históricas | Instantánea actual | Sólo si se congela a diario | — | Assets de Alpaca (instantánea actual) |
| **Stooq** (heredado) | Cotización diaria | Global | Retraso variable | Gratis | Sin términos API claros | Baja | — | — | No | — | Alpaca |

## 4. Reconstrucción operativa de la capa de datos

1. **Histórico de certificación**: `build_historical_request` fija 5Min/iex/raw/asc, ≤25 símbolos;
   `request_url` y `parse_request_url` imponen URL canónica; `fetch_all` sigue `next_page_token` (detecta
   repetición, sólo HTTP 200, sin redirecciones). `parse_bars_page` valida JSON, símbolos no pedidos,
   timestamps futuros respecto a `retrieved_at`, orden estrictamente creciente por símbolo, OHLC y `n`.
2. **Disponibilidad**: `availability_collector.observe` sondea cada ≤10 s tras el fin de la barra y registra
   último ausente / primero presente; `build_evidence` exige ≥100 observaciones y ≥5 sesiones **por
   símbolo**; `delay = ceil(max) + 5 s`, tope 900 s. Es una medición prospectiva honesta: modela la latencia
   de existencia, no la de estabilidad del contenido (QIE-AUD-503).
3. **Dataset congelado**: `available_at = event_start + 5 min + delay`; rechaza barras posteriores a
   `created_at`, duplicados entre páginas, páginas desordenadas; `certification_eligible` sólo si la
   evidencia está verificada. **No** compara con `retrieved_at` de cada página (QIE-AUD-502). Las
   exclusiones de sesión existen en el esquema pero nunca se rellenan (QIE-AUD-505).
4. **Pipeline**: agrupa por fecha UTC (correcto: la sesión regular 13:30-21:00 UTC no cruza medianoche),
   filtra a la sesión regular del calendario y exige sesión completa y contigua. Las barras pre/post
   mercado que Alpaca incluye quedan en el dataset pero fuera del análisis (verificado).
5. **Stream**: `stream_runtime` autentica, suscribe `bars` y pasa cada barra al supervisor; `stream_service`
   persiste en `stream_health` (SQLite, ledger hash-encadenado) y, si hay hueco, llama a `alpaca_minute`.
6. **FX**: `ecb_fx` convierte USD/EUR a EUR por USD, disponible desde 00:00 UTC del día siguiente.
7. **Calendario**: `alpaca_calendar` convierte horas de pared a UTC con la regla DST post-2007 y marca
   `early_close` si el cierre es antes de las 16:00; `market_clock` vuelve a validar 9:30 y 16:00/early.

## 5. Distinción evento / recepción / disponibilidad

| Dato | Evento | Recepción | Disponibilidad efectiva | Valoración |
|---|---|---|---|---|
| Barra histórica 5 min | `event_start`, `event_end` | `retrieved_at` por página | `event_end + delay` medido | Buena; falta exigir `available_at ≤ retrieved_at` (502) y versionar contenido (503) |
| Barra stream 1 min | `timestamp` | `received_at` (now_fn) | Persistida si `ts + 60 s ≤ received_at` | Buena para la primera emisión; ignora correcciones `updatedBars` |
| FX BCE | fecha de referencia | `retrieved_at` del XML | 00:00 UTC del día siguiente | Conservadora (pierde ~10 h de disponibilidad real); sin caducidad (504) |
| Calendario | fecha de sesión | `retrieved_at` | inmediata | Correcto |
| Catalizadores | `session_date` | — | `available_at` declarado en JSON manual | **No verificable** (501) |
| Métricas de universo | — | — | `available_at` declarado en JSON manual | **No verificable** (501, 506) |
| Noticias Yahoo/SEC (heredado) | `pubDate` / `updated` | sólo marca "seen" | — | No apto para backtest |

## 6. Auditoría de calidad de datos (lista del encargo)

| Tema | Estado | Evidencia |
|---|---|---|
| Barras incompletas | Parcial: protegidas en la ruta habitual, no en general | QIE-AUD-502 (script) |
| Datos atrasados | Medidos (disponibilidad empírica); sin tratar revisiones | QIE-AUD-503 |
| Duplicados | Correcto en histórico (página y entre páginas) y en stream | script PASS dup_in_page, dup_across_pages |
| Huecos | Histórico: sesión entera descartada sin traza; stream: falsos huecos irreparables | QIE-AUD-500, 505, 510 |
| Correcciones | No se consumen `updatedBars` ni correcciones/cancelaciones | QIE-AUD-503 |
| Fuera de sesión | Correcto en pipeline y stream (filtrado por calendario) | script `premarket_bar_in_frozen_dataset` |
| Corporate actions / splits / dividendos | `adjustment=raw`. Para estrategias intradía sin overnight es lo correcto (no hay saltos dentro de la sesión). Nadie produce `CORPORATE_ACTION_UNRESOLVED` ni `corporate_action_clear` | KEEP raw; ADD fuente (Alpaca `/v1/corporate-actions`) para el gráfico diario y el universo |
| Cambios de ticker | Delegados al `asof` por defecto de Alpaca (día de la petición), no registrado | QIE-AUD-509 |
| Delistings | No hay universo histórico; sólo símbolos actuales | QIE-AUD-506 |
| Sesiones reducidas | Correcto (13:00 ET → 18:00 UTC en invierno) | script `calendar_dst_and_half_days` |
| DST | Correcto 2007+; años anteriores fallan cerrado | script PASS; QIE-AUD-511 (mantenimiento) |
| Calendario | Correcto; depende de Alpaca (snapshot de 45 días) | — |
| Conversión EUR/USD | Point-in-time conservadora; sin límite de antigüedad | QIE-AUD-504 |
| Provenance y hashes | Excelente en histórico, disponibilidad, calendario, FX; débil en evidencias manuales | QIE-AUD-501, 509 |
| Universo point-in-time | No existe | QIE-AUD-506 |

## 7. Hallazgos

Formato completo (26 campos) en `_work/findings-E05.json`. Resumen:

| ID | Sev. | Estado | Título |
|---|---|---|---|
| QIE-AUD-500 | P1 | confirmado | Minuto sin operación IEX → hueco irreparable, stream DEGRADED y caída del servicio tras 5 barras |
| QIE-AUD-501 | P1 | confirmado | Catalizadores y métricas de universo sin fuente: JSON manual; sin ellos todo es NO_TRADE |
| QIE-AUD-502 | P2 | confirmado | Barra incompleta aceptada si `created_at` es posterior al fin de la barra |
| QIE-AUD-503 | P2 | confirmado | Disponibilidad = primera aparición; dataset = versión final; sin `updatedBars` |
| QIE-AUD-504 | P2 | confirmado | FX BCE sin límite de antigüedad (85 días aceptados) |
| QIE-AUD-505 | P2 | confirmado | Exclusiones de sesión nunca registradas; descarte silencioso |
| QIE-AUD-506 | P2 | probable | Universo elegido con conocimiento actual; sin delistings |
| QIE-AUD-507 | P2 | confirmado | Volumen/VWAP/spread IEX tratados como consolidados |
| QIE-AUD-508 | P3 | confirmado | Fuentes heredadas (Yahoo con UA de navegador, Stooq...) fuera de alcance y con términos incompatibles |
| QIE-AUD-509 | P3 | confirmado | `asof` implícito; plan y versión de términos no registrados |
| QIE-AUD-510 | P3 | confirmado | No se detectan huecos al inicio/fin de sesión |
| QIE-AUD-511 | P3 | confirmado | Regla DST duplicada a mano en tres módulos |
| QIE-AUD-512 | P3 | confirmado | Caché de CIK SEC sin caducidad (heredado) |

### QIE-AUD-500 (P1) — detalle esencial

- **Ubicación**: `qie-paper/stream_health.py:110-124`, `qie-research/alpaca_minute.py:48-51`,
  `qie-paper/stream_service.py:49-61`, `qie-paper/stream_runtime.py:111-131`.
- **Fragmento**:
  ```python
  if previous is not None and minute > previous + 1:
      connection.execute("INSERT OR IGNORE INTO stream_gaps VALUES(?,?,?,?,?,NULL)", ...)
  ...
  if observed != expected:
      raise MinuteRepairError("minute repair response is incomplete")
  ```
- **Evidencia externa (A)**: la FAQ de Alpaca indica que una barra sólo se emite si ninguno de sus campos es
  0, por lo que un intervalo sin operaciones no produce barra; IEX supone ~2,5 % del volumen
  (historical-stock-data). Nivel D (foro, personal de Alpaca): con IEX hay más barras ausentes que con SIP.
- **Reproducción**: `python3 -I docs/audit/multidisciplinary/scripts/E05_data_checks.py` →
  `sparse_minute_repair FAIL`, `sparse_minute_health FAIL (DEGRADED, gap abierto)`,
  `stream_service_sparse_gap FAIL: StreamServiceError; 5 MARKET_FAILURE events, classes=[MinuteRepairError×5]`.
  Con un socket simulado que entrega minutos 0 y 2 (el 1 sin operaciones) y, en cada reconexión, sólo el
  siguiente minuto nuevo, el servicio muere al quinto fallo.
- **Corrección**: cerrar el hueco como `VERIFIED_EMPTY` cuando la respuesta histórica (consultada ≥30-60 s
  después) es válida pero no contiene el minuto, guardando el hash; sacar la reparación del bucle del socket.
- **Criterio de aceptación**: minutos sin barra no dejan huecos abiertos ni excepciones; las respuestas
  históricas con barras parciales siguen exigiendo cobertura exacta.

### QIE-AUD-501 (P1) — detalle esencial

- **Ubicación**: `qie-research/operator_cli.py:429-445`, `qie-research/replay_pipeline.py:15-29, 113-118`,
  `qie-research/strategies.py:212-216`, `qie-research/regime.py:251-254`.
- **Comportamiento**: catalyst `UNKNOWN` ⇒ compatibilidad `UNKNOWN` ⇒ `NO_TRADE` para las tres estrategias.
  La única forma de obtener `NONE/VERIFIED` es un JSON del operador con un `source_hash` de 64 hex que no se
  verifica contra ningún artefacto. Lo mismo para `UniverseMetric` (dólar-volumen mediano y spread).
- **Riesgo**: un JSON construido hoy con calendarios de resultados actuales introduce look-ahead (se
  "sabe" qué días no hubo catalizador); los resultados de certificación serían falsamente positivos.
- **Propuesta**: adaptador EDGAR (`data.sec.gov/submissions`, 8-K Item 2.02, `acceptanceDateTime` como
  `available_at`) para el histórico y registro diario congelado de anuncios para el prospectivo; métricas
  de universo calculadas desde el dataset congelado con as-of anterior a la sesión.

El resto de hallazgos sigue el mismo formato en el JSON.

## 8. Pruebas ejecutadas

| Comando | Resultado | Duración |
|---|---|---|
| `python3 -I docs/audit/multidisciplinary/scripts/E05_data_checks.py` | 19 comprobaciones: 10 PASS, 4 OBSERVED, 5 FAIL (500×3, 502, 504) | 0,16 s |
| `pytest` sobre 19 ficheros de mi ámbito (adapter, calendar, dataset, fetch_store, minute, availability×3, ecb_fx, market_clock, point_in_time, universe, chart_history, stream_health/runtime/service/supervisor, news, pelosi) | 89 passed, 8 subtests passed | 2,4 s |

Resultados detallados en `/tmp/qie-audit-E05/E05_data_checks.json`. Comprobaciones con fixtures sintéticos:
barras duplicadas/desordenadas (PASS), barra pre-mercado (se conserva en el dataset y se filtra en el
pipeline), barra con vwap 0 (rechaza la página entera: fail-closed), cambios DST 2026-03-08 y 2026-11-01 y la
semana en que Europa ya cambió de hora (PASS), medias sesiones 2026-11-27 y 2026-12-24 (PASS, `POST` a las
13:05 ET, barra 13:00-13:05 rechazada), FX en Lunes de Pascua (usa la tasa del jueves 2/4: conservador) y en
1 de mayo (usa 30/4), fila FX futura (rechazada), tasa de 85 días (aceptada: FAIL), calendario 2006 (falla
cerrado). Los tests existentes no cubren el caso de minuto IEX sin operaciones (el test de stream_service
usa una reparación con barras completas).

## 9. Investigación externa

Detalle con niveles en `_work/sources-E05.json`. Afirmaciones clave:

- Alpaca Basic: IEX en tiempo real, 30 símbolos WebSocket, historia desde 2016, 200 llamadas/min,
  limitación "latest 15 minutes" (página de planes, A). La política del repo coincide.
- IEX ≈ 2,5 % del volumen; SIP 100 % (Alpaca historical-stock-data, A). Ejemplo AAPL 2023-09-29:
  ~12.630 operaciones IEX elegibles frente a >535.000 consolidadas (FAQ, A).
- Sin barra si no hay operaciones; barras pre/post mercado incluidas; `updatedBars` tras operaciones
  tardías (FAQ y Real-time Stock Data, A). Barras recalculadas a los 30 s (Alpaca Learn, B/C de proveedor).
- `end` inclusivo, `adjustment` por defecto `raw`, `asof` por defecto el día actual, SIP sin suscripción
  exige `end` ≥ 15 min (referencia de la API y FAQ, A).
- SEC: 10 peticiones/s y User-Agent con contacto (A). BCE: ~16:00 CET, concertación ~14:10 CET, sin tasas
  en días de cierre TARGET, uso informativo (A). BLS: Employment Situation a las 08:30 ET con fechas
  publicadas (A). FRED/ALFRED: `realtime_start/end` permiten recuperar datos tal como se conocían (A).
- Nasdaq Trader SymDir: actualizado varias veces al día, sin versiones históricas documentadas (A).
- Yahoo: los términos prohíben el acceso automatizado sin permiso y el uso comercial (A, términos legales).
- Alpaca News (Benzinga) desde 2015, gratis durante la beta de 2022 con 200 llamadas/min (blog de 2022,
  B; vigencia actual **no confirmada**). Alpaca corporate actions `/v1/corporate-actions` (A; el plan que lo
  cubre no consta en la página).
- No verificado: cuota oficial actual de IEX publicada por IEX/Cboe (las búsquedas no devolvieron una
  cifra primaria accesible); términos de redistribución de Alpaca Market Data.

## 10. Puntuación: Datos y fuentes de información — 4,5 / 10

Criterios (0-10 cada uno, ponderados): procedencia y reproducibilidad 8,5 (25 %); corrección temporal /
point-in-time 6 (20 %); calidad y robustez operativa del feed 3 (20 %); cobertura de fuentes necesarias
para las decisiones del sistema 1,5 (20 %); representatividad del dato respecto a la hipótesis 3 (15 %).
Media ponderada ≈ 4,6 → 4,5. Cobertura de evaluación ~90 % de la capa de datos (no se auditó la API real
ni las licencias de redistribución). Justificación en `_work/score-E05.json`.

## 11. Respuestas a las preguntas de mi perfil

- **¿Distingue el sistema cuándo ocurrió algo y cuándo podía conocerse?** Sí para barras históricas
  (medición empírica, mejor práctica poco común), FX y calendario; no para catalizadores y universo, que son
  declaraciones manuales.
- **¿Tenemos suficientes datos y de suficiente calidad?** Precios: suficientes en cantidad (2016+, 5 min) y
  de calidad de proceso alta, pero de representatividad limitada (IEX). Contexto (catalizadores, macro,
  halts, universo histórico): **no**.
- **Fuentes que faltan** (ordenadas por impacto en decisiones):

| Fuente propuesta (gratuita) | Decisión que cambiaría | Experimento que demostraría su utilidad |
|---|---|---|
| SEC EDGAR 8-K Item 2.02 (`submissions` JSON, `acceptanceDateTime`) | Estado de catalizador por sesión (hoy UNKNOWN ⇒ NO_TRADE); exclusión de días de resultados | Comparar distribución de rango/volatilidad intradía y net R en sesiones con 8-K 2.02 frente al resto en datos 2016-2024 de desarrollo; utilidad si la diferencia es significativa (bootstrap) |
| Calendario de anuncios congelado a diario (registro propio) | Saber ex ante que hoy hay resultados (EDGAR sólo lo da ex post) | Paper: comparar tasa de stops en días con anuncio conocido vs no |
| Alpaca SIP histórico con `end` ≥ 15 min | Features de volumen relativo y VWAP con volumen consolidado | Correlación IEX vs SIP de cada feature; re-ejecutar el backtest con SIP y medir el cambio de net R |
| Alpaca stream `statuses`/LULD (halts) y `updatedBars` | Bloquear entradas durante halts; corregir cierres tardíos | Contar halts en el universo; diferencia first-bar vs updated-bar |
| BLS/BEA/FOMC calendario oficial (08:30 ET, 14:00 ET) | Régimen "evento macro" (no operar en la primera barra tras CPI/NFP/FOMC) | Comparar slippage/volatilidad de las barras 08:30-10:00 ET en días de evento vs control |
| FRED/ALFRED (tipos, VIX diario `VIXCLS`) | Filtro de régimen de volatilidad diario as-of | Estratificar net R por terciles de VIX del día anterior |
| Alpaca corporate actions | `corporate_action_clear`, gráfico diario ajustado | Contar splits/fusiones en el universo y verificar exclusión |
| Nasdaq Trader SymDir congelado a diario | Universo point-in-time propio a partir de hoy | Ninguno retrospectivo (sólo construye historia hacia delante) |

  No aportan valor a un sistema intradía de 1 acción y 200 EUR: insider transactions (Form 4), flujos
  institucionales (13F, trimestral y con 45 días de retraso), PTR del Congreso (hasta 45 días), sentimiento
  de redes, breadth intradía completo (requiere SIP de todos los valores; no gratuito en tiempo real).
- **Fuentes que sobran**: todas las de `trader-*` para QIE (Yahoo, Stooq, House Clerk, Nasdaq Trader en
  su uso actual); `chart_history` 1Day sin ajustar es sólo visual (aceptable si se rotula).
- **Estrategias no certificables bajo las restricciones actuales**: las tres (ORB, VWAP pullback, mean
  reversion) hasta resolver QIE-AUD-501; VWAP_PULLBACK y cualquier regla basada en `relative_volume20` o
  spread no son certificables con IEX solo salvo que se demuestre equivalencia con SIP (QIE-AUD-507).
  Cualquier estrategia que necesite NBBO, profundidad o cola es no certificable a 0 EUR.

## 12. Recomendaciones (KEEP / IMPROVE / REPLACE / REMOVE / ADD)

- KEEP: hashing y bytes crudos; URL canónica; medición empírica de disponibilidad por símbolo; `raw` para
  intradía; calendario con hash; regla FX conservadora; filtrado por sesión regular en el pipeline.
- IMPROVE: reparación de huecos (500), `available_at ≤ retrieved_at` (502), versionado de contenido (503),
  caducidad FX (504), exclusiones registradas (505), `asof` y plan en manifiesto (509), huecos de
  apertura (510).
- ADD: adaptador EDGAR de catalizadores, SIP histórico para investigación, halts/LULD, calendario macro
  oficial, corporate actions, congelado diario de listados.
- REMOVE (de QIE): fuentes Yahoo/Stooq heredadas.
- BLOCK: certificación de cualquier estrategia con evidencias de catalizador/universo manuales.

Reglas y filtros evaluados individualmente en `_work/rules-E05.json`.

## 13. Incertidumbres residuales

- No se observó la API real: frecuencia de minutos sin barra IEX por símbolo y tasa de revisiones son
  estimaciones cualitativas apoyadas en documentación.
- Disponibilidad actual y gratuidad de Alpaca News y corporate actions para el plan Basic no confirmadas.
- Términos de redistribución de datos de Alpaca no revisados.
- Impacto cuantitativo del sesgo de universo (506) y de IEX (507) no medido: requiere los experimentos
  propuestos.
