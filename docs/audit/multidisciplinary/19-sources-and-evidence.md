# 19 — Fuentes y evidencia

Se usaron 96 fuentes externas únicas, consolidadas a partir de los fragmentos `_work/sources-E??.json`. Por nivel: A: 53, B: 26, C: 14, D: 3. **Se leyeron 74.** Las demás se identificaron con el buscador pero no se pudieron abrir, casi siempre por el límite de uso o por bloqueos de WebFetch. Las fuentes no leídas no sostienen ningún hallazgo confirmado: aparecen solo como referencia o como hipótesis.

## Reglas aplicadas

- **Nivel A** (Alpaca, FINRA, SEC, NYSE, BCE, CNMV y documentación oficial): sostiene afirmaciones de hecho sobre APIs, mercados y normativa.
- **Nivel B** (literatura revisada, SSRN, NBER, arXiv): sostiene el fundamento de las estrategias y de los métodos estadísticos. Cuando una fuente es un *preprint*, se indica.
- **Nivel C** (proyectos y documentación técnica): sirve para comparar arquitecturas. Las comparaciones de E07 con LEAN, NautilusTrader y Backtrader no se verificaron en la web y constan como nivel C sin leer.
- **Nivel D** (foros): sirve solo para detectar hipótesis. Ejemplo: que las patas de un bracket `day` expiran al cierre (QIE-AUD-201) procede de un foro y por eso queda como **probable**.

## Discrepancias entre fuentes

- **Cuota de IEX en el volumen consolidado.** Alpaca (nivel A) da ≈2,5 % (E05); la prensa sectorial (nivel C) da 3–5 % (E04). Se adopta la cifra de nivel A; la conclusión no cambia.
- **Regla PDT.** FINRA RN 26-10 elimina el mínimo de 25.000 USD desde el 2026-06-04, con transición hasta el 2027-10-20 (E02, E10). Alpaca no indica qué regla aplica hoy: queda pendiente de confirmar en la cuenta.
- **Coste de conversión EUR→USD en Alpaca.** No está publicado en lo consultado; E10 usa un supuesto del 0,5–1,5 %, señalado como tal.

## Evidencia interna reproducible

| Script | Experto | Qué demuestra |
|---|---|---|
| `scripts/E01_replay_horizon.py`, `E01_synthetic_pipeline.py` | E01 | C01: 0,31R frente a 1,63R para la misma señal; 0 objetivos en 192 operaciones |
| `scripts/E01_regime_vol.py` | E01 | C16: entre el 15 y el 37 % de un paseo aleatorio sale etiquetado como UPWARD_TREND |
| `scripts/E01_orb_fixture_scan.py`, `E02_legacy_and_universe_rules.py` | E01, E02 | C13: 14 de 16 candidatos ORB superan los 50 USD; 3 de 41 rupturas son ejecutables |
| `scripts/E02_orb_wall_stop_vs_atr.py`, `E02_strategy_timing_rules.py` | E02 | Stops frente a ATR5; el coste en R; reglas de horario |
| `scripts/E03_negative_control.py`, `E03_positive_control.py`, `E03_intrabar.py` | E03 | C14: 0 % de falsos positivos en 2.000 experimentos; potencia ≈0 con +0,20R; sesgo de +0,07–0,11R del fill limit |
| `scripts/E04_fault_injection.py` | E04 | C10: 18 escenarios del ciclo de orden |
| `scripts/E05_data_checks.py` | E05 | C11 y datos: 19 comprobaciones (10 PASS, 4 OBSERVED, 5 FAIL) |
| `scripts/E06_risk_bypass_stress.py`, `E06_ruin_simulation.py`, `E06_universe_eligibility.py` | E06 | C02 (T01), C04, C05; P(perder 20 EUR antes de 300 operaciones \| E=0) = 0,72 |
| `scripts/E07_structure.py`, `E07_repro.py`, `E07_perf.py` | E07 | C18 (5 de 5), C09, rendimiento |
| `scripts/E08_injection_probe.py` | E08 | C06: 7 debilidades de inyección de prompt |
| `scripts/E09_fault_injection.py`, `E09_line_coverage.py` | E09 | C07–C10: 15 escenarios; cobertura por línea aproximada |
| `scripts/E10_viability.py` | E10 | C13 y C17: escenarios de capital |

Todos se ejecutan con `python3 -I docs/audit/multidisciplinary/scripts/<script>.py` desde la raíz del repositorio, sin red ni credenciales. Escriben sus salidas en `/tmp/qie-audit-EXX/`.

## Registro completo de fuentes

Tabla generada por `scripts/build_deliverables.py`. Las columnas son URL, autor, fecha, afirmación, si se leyó, los expertos que la usaron y sus limitaciones.

| Nivel | Fuente (URL) | Autor/organización | Fecha | Afirmación respaldada | Leída | Expertos | Limitaciones |
|---|---|---|---|---|---|---|---|
| A | https://alpaca.markets/blog/alpaca-completes-eea-passporting-to-29-countries-expanding-access-to-regulated-investment-services-across-europe/ | Alpaca | 2026-07-07 | WealthKernel Spain, A.V., S.L.U., CNMV n.º 328; pasaporte MiFID II a 29 países del EEE; orientado a B2B | sí | E10 | Blog corporativo; no describe acceso minorista directo |
| A | https://alpaca.markets/support/countries-alpaca-is-available | Alpaca | 2026-02 | No lista países; remite a soporte; brokerage por Alpaca Securities LLC (FINRA/SIPC) | sí | E10 | Disponibilidad para España no confirmada |
| A | https://alpaca.markets/support/international-use-fund-account | Alpaca | 2022-11 | Internacionales financian vía Rapyd o transferencia; solo se depositan USD | sí | E10 | Sin costes de cambio; página antigua |
| A | https://alpaca.markets/support/regulatory-fees | Alpaca | 2026-02 | SEC fee y TAF en ventas, redondeo al céntimo, TAF con tope | sí | E10 | Sin cifras |
| A | https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/ | Cloudflare | n/d | Sin aplicación Access, la app publicada por túnel es accesible para cualquiera en Internet | sí | E09 | Leída parcialmente (100k de 120k caracteres) |
| A | https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/ | Cloudflare | n/d | cloudflared crea conexiones salientes a Cloudflare | sí | E09 | No responde sobre Access por defecto |
| A | https://docs.alpaca.markets/docs/about-market-data-api | Alpaca | consultado 2026-12-03 | Plan Basic: tiempo real solo IEX; histórico con restricción de últimos 15 min; 30 símbolos WebSocket; 200 req/min histórico. | sí | E04,E10 | No da cuota de IEX. |
| A | https://docs.alpaca.markets/docs/historical-stock-data-1 | Alpaca | consultado 2026-12-03 | IEX ~2,5 % del volumen; SIP 100 % | sí | E05 | Cifra del proveedor, no de IEX |
| A | https://docs.alpaca.markets/docs/orders-at-alpaca | Alpaca | consultado 2026-12-03 | Bracket: TIF day/gtc, extended_hours no soportado, patas activas tras fill completo, cancelación de una cancela el grupo, regla stop >= 0,01 bajo precio base, sub-penny rechazado, semántica day (cancelada tras la subasta | sí | E04,E09 | No menciona 'held' ni group_id/group_role. |
| A | https://docs.alpaca.markets/docs/paper-trading | Alpaca | consultado 2026-12-03 | Fills paper contra NBBO cuando la orden es marketable, sin comprobar tamaño, parciales aleatorios 10 %, no simula impacto, slippage por latencia, cola, mejora de precio, tasas ni dividendos; cuentas paper solo IEX. | sí | E04,E10 | No dice qué feed de quotes usa para fills. |
| A | https://docs.alpaca.markets/docs/real-time-stock-pricing-data | Alpaca | consultado 2026-12-03 | Barras emitidas tras cada minuto; barras actualizadas a la media hora por operaciones tardías. | sí | E04,E05 | No dice si hay barras sin operaciones. |
| A | https://docs.alpaca.markets/docs/regulatory-fees | Alpaca | página mod. 2026-11-24, consultada 2026-12-03 | Tasas redondeadas al céntimo hacia arriba; TAF solo ventas; CAT compras y ventas | sí | E01,E10 | No da tarifas vigentes |
| A | https://docs.alpaca.markets/docs/trading-api | Alpaca | consultado 2026-12-03 | Ninguna afirmación útil sobre rate limits o idempotencia del Trading API. | sí | E04 | Sin datos de 429. |
| A | https://docs.alpaca.markets/docs/understanding-finras-new-intraday-margin-rule-and-the-end-of-pdt | Alpaca | modificada 2026-11-24 | Transición de 12 meses; la firma puede aplicar PDT antigua o la nueva regla | sí | E10 | No dice qué aplica hoy Alpaca a cada cuenta ni a paper |
| A | https://docs.alpaca.markets/docs/websocket-streaming | Alpaca | consultado 2026-12-03 | Lista de eventos trade_updates (15), campos qty/price por evento y position_qty, binary frames en paper, formatos auth/listen. | sí | E04,E09 | No documenta replay tras reconexión; ejemplo de order sin group_*. |
| A | https://docs.alpaca.markets/reference/deleteorderbyorderid | Alpaca | consultado 2026-12-03 | DELETE: 422 si no cancelable, 'otherwise accepted with return status 204'. | sí | E04 | No afirma que 204 implique cancelada. |
| A | https://docs.alpaca.markets/reference/getorderbyorderid | Alpaca | consultado 2026-12-03 | nested=true agrupa patas en legs. | sí | E04 | Esquema de respuesta no renderizado. |
| A | https://docs.alpaca.markets/reference/postorder | Alpaca | consultado 2026-12-03 | client_order_id <= 128 caracteres; TIF y order_class; 403/422. | sí | E04 | 429 y unicidad estricta no documentadas en la página. |
| A | https://docs.alpaca.markets/us/changelog/2026-10-08-order-group-db02af7 | Alpaca | 2026-10-08 | group_id/group_role añadidos como campos opcionales en Order/OrderLeg (REST v2 y SSE Broker). | sí | E04 | No menciona WebSocket trade_updates ni paper. |
| A | https://docs.alpaca.markets/us/docs/about-market-data-api | Alpaca | consultado 2026-12-03 | Basic: IEX, 30 símbolos WS, historia desde 2016, 200 llamadas/min, 'latest 15 minutes' | sí | E05 | No vincula explícitamente los 15 min al SIP |
| A | https://docs.alpaca.markets/us/docs/historical-news-data | Alpaca | consultado 2026-12-03 | Noticias con created_at y símbolos; streaming disponible | sí | E05 | No indica plan ni historia |
| A | https://docs.alpaca.markets/us/docs/market-data-faq | Alpaca | consultado 2026-12-03 | Barra sólo si ningún campo es 0 (sin operaciones no hay barra); ejemplo AAPL IEX vs SIP; SIP sin suscripción end>=15 min | sí | E05 | No trata revisiones históricas |
| A | https://docs.alpaca.markets/us/docs/orders-at-alpaca | Alpaca | desconocida | Semántica de bracket/TIF (a verificar) | no | E06 | Solo título en resultados de WebSearch; WebFetch bloqueado por límite de uso |
| A | https://docs.alpaca.markets/us/docs/orders-at-alpaca.md | Alpaca | consultado 2026-12-03 | Bracket: time_in_force day o gtc; sin horario extendido; orden day sin llenar se cancela tras la subasta de cierre; stop elegido pasa a mercado sin garantia de precio. | sí | E02 | No dice si las patas heredan el TIF. |
| A | https://docs.alpaca.markets/us/docs/working-with-orders | Alpaca | consultado 2026-12-03 | Ninguno util (ejemplos bracket con day/gtc). | sí | E02 | No responde la pregunta. |
| A | https://docs.alpaca.markets/us/reference/corporateactions-1 | Alpaca | consultado 2026-12-03 | Endpoint /v1/corporate-actions con splits, dividendos, cambios de nombre | sí | E05 | Plan que lo cubre no indicado |
| A | https://docs.alpaca.markets/us/reference/postorder.md | Alpaca | desconocida | Parámetros de POST /v2/orders (a verificar) | no | E06 | No accedido |
| A | https://docs.alpaca.markets/us/reference/stockbars | Alpaca | consultado 2026-12-03 | end inclusivo; adjustment por defecto raw; asof por defecto el día actual | sí | E05 | — |
| A | https://docs.python.org/3/library/http.server.html | Python Software Foundation | 2026 (docs 3.x) | http.server 'is not recommended for production' | sí | E09 | No trata despliegue detrás de túneles |
| A | https://docs.python.org/3/library/msvcrt.html | Python Software Foundation | n/d | msvcrt.locking como lock de SO en Windows | no | E07 | No consultada en esta sesion |
| A | https://ethics.house.gov/periodic-transaction-report-calculator | U.S. House Committee on Ethics | s.f. (consultado 2026-12-03) | Plazo PTR: el anterior de 30 días desde conocimiento y 45 días desde la transacción | sí | E08 | Solo House |
| A | https://finra.org/investors/insights/guardrails-market-volatility | FINRA | 2024-11-26 | LULD: bandas 5 % Tier 1 / 10 % Tier 2 (>3 USD), duplicadas 15:35-16:00 para Tier 1; estado limite 15 s; pausa 5 min. | sí | E02 | Resumen divulgativo; el plan oficial esta en luldplan.com (no consultado). |
| A | https://fred.stlouisfed.org/docs/api/fred/realtime_period.html | FRED / St. Louis Fed | consultado 2026-12-03 | realtime_start/end y ALFRED para datos tal como se conocían | sí | E05 | Requiere API key gratuita |
| A | https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | OWASP GenAI Security Project | 2025 | Definición de inyección indirecta y mitigaciones: mínimo privilegio, aprobación humana, segregar contenido externo | sí | E08,E09 | Guía, no norma |
| A | https://github.com/alpacahq/alpaca-mcp-server | Alpaca (GitHub) | n/d | ALPACA_PAPER_TRADE=false habilita live; instalación vía uvx | sí | E09 | Sin pauta general de fijar versión V2 |
| A | https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata | Microsoft | n/d | DPAPI: descifra el mismo usuario en la misma máquina; MAC incluido; entropía opcional | sí | E09 | No cubre malware del mismo usuario explícitamente |
| A | https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html | Yahoo | consultado 2026-12-03 | Prohibido el acceso automatizado sin permiso; uso personal no comercial | sí | E05 | Leído parcialmente (100k de 127k caracteres) |
| A | https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2025/c11-ganancias-perdidas-patrimoniales/ganancias-perdidas-patrimoniales-que-no-bi/perdidas-patrimoniales-que-no-se-tales.html | AEAT | Manual IRPF 2025 | Regla de los dos meses (valores cotizados) y un año (no cotizados); integración diferida al transmitir los valores recomprados | sí | E10 | — |
| A | https://sede.agenciatributaria.gob.es/Sede/todas-gestiones/impuestos-tasas/declaraciones-informativas/modelo-720-decla_____sobre-bienes-derechos-extranjero_/preguntas-frecuentes/frecuencia-presentacion-declaracion.html | AEAT | consultado 2026-12-03 | Nueva presentación si el bloque aumenta más de 20.000 EUR | sí | E10 | No menciona los 50.000 EUR |
| A | https://www.bls.gov/schedule/news_release/empsit.htm | BLS | consultado 2026-12-03 | Employment Situation 08:30; fechas futuras publicadas | sí | E05 | — |
| A | https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html | BCE | consultado 2026-12-03 | Publicación ~16:00 CET, concertación ~14:10 CET, sin tasas en cierre TARGET, uso informativo | sí | E05 | — |
| A | https://www.finra.org/rules-guidance/guidance/trading-activity-fee | FINRA | consultado 2026-12-03 | Migración del sistema TAF a E-Bill el 2026-07-01 (no cambio de tarifa) | sí | E10 | Sin tarifas |
| A | https://www.finra.org/rules-guidance/notices/26-10 | FINRA | 2026-04-20 | Margenes intradia sustituyen la regla PDT y el minimo de 25.000 USD; vigor 2026-06-04, fases hasta 2027-10-20; aplica a cuentas de margen. | sí | E02,E10 | No trata cuentas de efectivo. |
| A | https://www.finra.org/rules-guidance/rulebooks/corporate-organization/section-1-member-regulatory-fees | FINRA | consultado 2026-12-03 | TAF 0,000166 USD por acción en ventas, máximo 8,30 USD por operación | sí | E10 | La página tiene versiones por periodo; no confirmé que la cifra mostrada sea la del periodo oct-dic 2026 |
| A | https://www.irs.gov/instructions/iw8ben | IRS | — | Instrucciones del formulario W-8BEN | no | E10 | No abierta (solo aparece en la búsqueda) |
| A | https://www.luldplan.com/ | LULD Plan participants | consultado 2026-12-03 | Bandas 5 %/10 % (Tier1/Tier2 > 3 USD), limit state 15 s, pausa de 5 min, bandas dobladas en los últimos 25 min. | sí | E04 | Resumen; no el texto completo del plan. |
| A | https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs | Nasdaq | consultado 2026-12-03 | Contenido y campos del SymDir; actualizado durante el día | sí | E05 | No documenta versiones históricas |
| A | https://www.nyse.com/markets/hours-calendars | NYSE | consultado 2026-12-03 | Festivos y cierres a las 13:00 de 2026-2027 coinciden con NYSE_HOLIDAYS/NYSE_EARLY_CLOSE del legado; sesion 9:30-16:00. | sí | E02 |  |
| A | https://www.sec.gov/os/accessing-edgar-data | SEC | consultado 2026-12-03 | 10 req/s; User-Agent con contacto | sí | E05,E08 | — |
| A | https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2 | SEC | 2026 | Section 31: 20,60 USD por millón desde 2026-04-04 (0 hasta 2026-04-03) | sí | E10 | Vigente hasta 60 días tras la apropiación FY2027 |
| A | https://www.sqlite.org/lang_transaction.html | SQLite | n/d | BEGIN IMMEDIATE adquiere el lock de escritura al iniciar la transaccion | no | E07 | No consultada en esta sesion; comportamiento verificado empiricamente con R1 |
| A | https://www.sqlite.org/wal.html | SQLite | n/d | WAL: sync por commit con FULL; no funciona en FS de red; checkpoints | sí | E09 | — |
| A | https://www3.agenciatributaria.gob.es/static_files/Sede/Procedimiento_ayuda/GI34/Recopilacion_FAQ_720_11.03.2022.pdf | AEAT | 2022-03-11 | Ejemplos de las FAQ aplican el umbral de 50.000 EUR del modelo 720 | sí | E10 | No hay una frase única con la regla por bloque |
| B | https://abarbon.com/papers/a-profitable-day-trading-strategy-for-the-u-s-equity-market | Barbon (página del working paper de Zarattini, Barbon, Aziz) | rev. 2024-05-28 | ORB 5 min en stocks in play: >1.600 % neto 2016-2023, Sharpe 2,81 | sí | E01 | Working paper no revisado; coautores comerciales |
| B | https://alpaca.markets/blog/introducing-news-api-for-real-time-fiancial-news | Alpaca | 2022-02-07 | News API Benzinga desde 2015, gratis en beta, 200 llamadas/min | sí | E05 | Posiblemente obsoleto |
| B | https://alpaca.markets/learn/stock-minute-bars | Alpaca | sin fecha | Barra calculada 1 s tras el minuto y recalculada a los 30 s | sí | E05 | Artículo divulgativo del proveedor |
| B | https://arxiv.org/abs/2302.12173 | Greshake et al. (arXiv; AISec 2023) | 2023 | Inyección indirecta compromete aplicaciones integradas con LLM | no | E08 | Consultado solo vía resultados de búsqueda (título/URL) |
| B | https://arxiv.org/abs/2304.07619 | Lopez-Lira, Tang (arXiv v6) | 2025-10-28 | LLM predice deriva tras titulares, más en small caps y malas noticias; decae con adopción | sí | E08 | Preprint; costes no tratados en resumen |
| B | https://arxiv.org/abs/2309.17322 | Glasserman, Lin (arXiv) | 2023-09-29 | Sesgo de anticipación y efecto distracción en backtests de sentimiento con GPT | sí | E08 | Preprint |
| B | https://bm.hkust.edu.hk/bizinsight/2026/01/finbert-large-language-model-extracting-information-financial-text | HKUST Business School (sobre Huang, Wang, Yang, CAR, DOI 10.1111/1911-3846.12832) | 2026-01-16 | FinBERT supera a Loughran-McDonald y modelos ML clásicos en sentimiento de frases financieras | sí | E08 | Resumen secundario del paper |
| B | https://econometricsociety.org/publications/econometrica/browse/2000/09/01/reality-check-data-snooping | White | 2000, Econometrica 68(5) | Reality Check para data snooping sobre el mejor de muchos modelos | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://econpapers.repec.org/RePEc:bla:jfinan:v:65:y:2010:i:4:p:1369-1407 | Heston, Korajczyk, Sadka (JF) | 2010 | Periodicidad de media hora; reversión corto plazo por liquidez y rebote bid-ask | sí | E01 | Transversal, universo amplio |
| B | https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32 | McLean, Pontiff (JF) | 2016 | Bibliografía del estudio de decaimiento | sí | E01 | Abstract no disponible en la página |
| B | https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414 | Gao, Han, Li, Zhou (JFE) | 2018 | Market intraday momentum en SPY 1993-2013 | sí | E01,E02 | Muestra antigua; persistencia no verificada |
| B | https://econpapers.repec.org/RePEc:eee:jfinec:v:70:y:2003:i:2:p:223-260 | Chan (JFE 70(2):223-260) | 2003 | Referencia bibliográfica; tesis deriva-con-noticia / reversión-sin-noticia tratada como hipótesis | no | E08 | Resumen no accesible en las páginas consultadas |
| B | https://ideas.repec.org/a/bla/jfinan/v61y2006i5p2365-2394.html | Avramov, Chordia, Goyal (JF) | 2006 | Beneficios contrarian de corto plazo menores que costes | sí | E01 | Horizonte semanal |
| B | https://ideas.repec.org/a/eee/pubeco/v207y2022ics0047272722000044.html | Belmont, Sacerdote, Sehgal, Van Hoek (J. Public Economics 207) | 2022 | Sin rendimiento superior de miembros del Congreso 2012-2020; compras House -26 pb a 6 meses | sí | E08 | No testa copia directa; horizonte meses |
| B | https://ideas.repec.org/a/taf/emetrv/v23y2004i1p53-70.html | Politis, White | 2004, Econometric Reviews 23(1) | Selección automática de longitud de bloque | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://ideas.repec.org/p/chf/rpseri/rp2498.html | Zarattini, Barbon, Aziz (SFI RP 24-98) | 2024-03 | ORB restringido a 'stocks in play' (actividad anormal, sobre todo por noticias); comparacion ORB 5/15/30/60 min. | sí | E02,E08 | Working paper no revisado; coautor de firma de formacion; cifras de rendimiento no verificadas ni aceptadas como evidencia. |
| B | https://ideas.repec.org/p/spa/wpaper/2019wpecon47.html | Chague, De-Losso, Giovannetti (FEA-USP WP) | 2019 | 97 % de los day traders pierden; sin aprendizaje | sí | E01 | Futuros de Brasil; working paper |
| B | https://nber.org/papers/w20592 | Harvey, Liu, Zhu | 2014 WP / RFS 29(1) 2016 | Umbral t≈3 por multiple testing en factores | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://papers.ssrn.com/abstract=2326253 | Bailey, Borwein, López de Prado, Zhu | 2014-2017 (J. Computational Finance) | PBO mediante CSCV | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://papers.ssrn.com/abstract=2460551 | Bailey, López de Prado | 2014 (J. Portfolio Management) | Deflated Sharpe Ratio corrige sesgo de selección por número de ensayos y no normalidad | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://projecteuclid.org/journals/statistical-science/volume-18/issue-2/The-Impact-of-Bootstrap-Methods-on-Time-Series-Analysis/10.1214/ss/1063994977.pdf | Politis | 2003, Statistical Science 18(2) | Revisión de bootstrap de bloques / stationary bootstrap (Politis-Romano 1994) | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://public.econ.duke.edu/~ap172/Patton_Politis_White_2009.pdf | Patton, Politis, White | 2009, Econometric Reviews 28(4) | Corrección de la longitud de bloque del stationary bootstrap | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://rpc.cfainstitute.org/research/cfa-digest/2016/06/does-academic-research-destroy-stock-return-predictability-digest-summary | CFA Institute (resumen de McLean y Pontiff) | 2016 | -26 pp fuera de muestra, -58 pp tras publicación, 97 predictores | sí | E01 | Fuente secundaria |
| B | https://typeset.io/pdf/a-test-for-superior-predictive-ability-1fbgz05jht | Hansen | 2005, JBES | Test SPA, más potente que Reality Check | no | E03 | Solo resultado de buscador (título/URL); WebFetch no disponible por límite de uso: contenido no leído en esta sesión. |
| B | https://www.cboe.com/insights/posts/2025-u-s-equities-year-in-review | Cboe | 2025 | (cuota de mercado de bolsas) | no | E05 | No consultado: sólo aparece en resultados de búsqueda |
| B | https://www.nber.org/papers/w35041 | Chen, Sacerdote (NBER WP 35041) | 2026-04 | Carteras del Congreso infra- o igual rendimiento 2012-2023; siguen señales públicas | sí | E08 | Working paper no revisado |
| C | https://concretumgroup.com/volume-weighted-average-price-vwap-the-holy-grail-for-day-trading-systems/ | Zarattini, Aziz (Concretum Group) | 2023 | VWAP long/short en QQQ 2018-2023, Sharpe 2,1 | sí | E01 | Comercial; no revisado; índice y cortos |
| C | https://github.com/QuantConnect/Lean | QuantConnect | n/d | Motor por eventos con paridad backtest/vivo y modelos enchufables | no | E07 | No consultada en esta sesion; conocimiento previo del auditor |
| C | https://github.com/lballabio/QuantLib | QuantLib project | n/d | Biblioteca de valoracion de derivados; no relevante para QIE | no | E07 | No consultada en esta sesion |
| C | https://github.com/mementum/backtrader | Daniel Rodriguez | n/d | Bucle por barra Strategy.next() en Python puro | no | E07 | No consultada en esta sesion |
| C | https://github.com/nautechsystems/nautilus_trader | Nautech Systems | n/d | Estrategia identica en backtest y live; bus de mensajes; risk engine | no | E07 | No consultada en esta sesion |
| C | https://github.com/nccgroup/singularity/wiki/Preventing-DNS-Rebinding-Attacks | NCC Group | n/d | Mitigación DNS rebinding: allowlist de Host, autenticación, TLS | sí | E09 | Proyecto de referencia, no norma |
| C | https://github.com/polakowo/vectorbt | Oleg Polakow | n/d | Backtest vectorizado NumPy/Numba para barridos de parametros | no | E07 | No consultada en esta sesion |
| C | https://huggingface.co/ProsusAI/finbert | ProsusAI (Hugging Face model card) | s.f. | FinBERT BERT-base ~0,1B, etiquetas pos/neg/neu, pesos CC BY-NC-SA 4.0 | sí | E08 | Licencia no comercial |
| C | https://sraf.nd.edu/loughranmcdonald-master-dictionary/ | Notre Dame SRAF (Loughran, McDonald) | s.f. | Diccionario financiero de 7 categorías; gratis para investigación académica | sí | E08 | Licencia comercial aparte |
| C | https://www.cuatrecasas.com/es/portugal/fiscalidad/art/irpf-incremento-tipo-ahorro-2025 | Cuatrecasas | 2025 | Ley 7/2024: tramo del ahorro de más de 300.000 EUR al 30 % desde 2025 | sí | E10 | No reproduce la escala completa |
| C | https://www.marketsmedia.com/iex-is-fastest-growing-equities-exchange/ | Markets Media | 2026-11-05 | Cuota de IEX en renta variable: 2,75 % (julio 2025) a >5 % (2ª quincena oct. 2026). | sí | E04 | Prensa sectorial; no precisa si es volumen total o mostrado. |
| C | https://www.marketsmedia.com/outlook-2026-bryan-harkins-iex-group/ | Markets Media (entrevista IEX) | 2025-12-30 | IEX ~6 % de la cuota de bolsas de EE. UU., excluyendo OTC. | sí | E02 | Cifra declarada por la propia IEX. |
| C | https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/ | QuantConnect | consultado 2026-12-03 | Implementacion ORB: RVOL primeros 5 min vs media 14 dias > 1, top 20; ATR(14d) > 0,50 USD; buy-stop en maximo del rango; stop por ATR; salida al cierre. | sí | E02 | Implementacion de terceros; multiplicador del stop no publicado en la pagina. |
| C | https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/p1 | QuantConnect | s.f. | Reglas detalladas (RV primeros 5 min frente a 14 días, top-20, stop ATR, EOD); Sharpe 2,4 en 2016 | sí | E01 | Solo 2016; comentarios D sobre debilidad en otros periodos |
| D | https://forum.alpaca.markets/t/bracket-limit-order-time-in-force-applies-to-tp-and-sl-orders-too/7334 | Usuario del foro Alpaca (timkofu) | 2021-11-06 | Patas TP/SL canceladas al dia siguiente con bracket limit day. | sí | E02,E06 | Informe de usuario, antiguo; no oficial. |
| D | https://forum.alpaca.markets/t/bracket-orders-should-be-able-to-specify-time-in-force/15060 | Foro Alpaca (usuarios) | desconocida | Limitaciones de TIF en brackets (a verificar) | no | E06 | No accedido |
| D | https://forum.alpaca.markets/t/missing-minute-data-for-several-stocks/13223 | Alpaca (staff en foro) | 2024-06-22 | 'No valid trades then no bar'; más huecos con IEX | sí | E05 | Foro; sólo como apoyo |
