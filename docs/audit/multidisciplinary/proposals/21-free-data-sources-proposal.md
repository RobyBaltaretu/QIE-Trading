# 21 — PROPUESTA: fuentes de datos gratuitas para QIE

> **ESTADO: PROPUESTA SUJETA A EVALUACIÓN. No es una decisión aprobada.**
> No modifica las restricciones aprobadas (0 EUR/mes, Alpaca Paper, live prohibido). Cada fuente marcada ADOPT o TRIAL debe superar el experimento indicado antes de integrarse en la ruta certificable. Elaborada el 2026-12-04 sobre el commit auditado `0c8ad5b`.

## Cómo se elaboró

Se consultó al comité de diez expertos de la auditoría. Al reanudar las diez sesiones, todas agotaron el límite de uso de la cuenta antes de escribir su propuesta.

- **E05 (datos)** se reanudó con un encargo acotado y completó su catálogo (`_work/data-proposal-E05.json`), que está incorporado en este documento.
- **Los otros nueve expertos.** Su posición sale de sus propios informes de auditoría (03–12), que ya contienen sus necesidades de datos, y de verificaciones nuevas hechas por el coordinador (fuentes al final del documento).

Es una limitación de método: esas nueve posiciones no son una consulta nueva.

## 1. Corrección de la premisa

La pregunta parte de dos ideas: que Alpaca no ofrece gráficos completos en tiempo real, y que tampoco ofrece un histórico. **La primera es cierta. La segunda no.**

**Tiempo real.** El plan Basic (gratuito) solo da tiempo real de IEX en acciones. El websocket admite 30 símbolos y el histórico arranca en 2016. El tiempo real de todas las bolsas exige Algo Trader Plus, a 99 USD/mes. IEX es una sola bolsa, así que su último precio y su cotización pueden separarse del NBBO.

**Histórico.** El plan gratuito da acceso **sin restricción** a los datos históricos de acciones. Lo único vedado son los últimos 15 minutos. Fuera de esa ventana se pueden pedir trades, cotizaciones y barras **consolidadas (SIP)**, y son los mismos datos que recibe quien paga.

**Consecuencia:** el histórico para investigar y aprender **ya es gratuito y consolidado en Alpaca**, desde 2016. Lo que no es gratis es el tiempo real consolidado. En EE. UU. no existe una alternativa legal gratuita que lo iguale: el coste lo imponen las tasas de las bolsas, no el proveedor.

## 2. Qué necesita cada perfil

| Experto | Necesidad de datos (de su informe y de esta consulta) | ¿La cubre algo gratuito? |
|---|---|---|
| E01 Quant | ORB v2 sobre *stocks in play*: volumen relativo **consolidado**, gap y premarket, catalizador fechado, universo point-in-time con delistados | Volumen y gap: SIP histórico de Alpaca. Catalizador: EDGAR o noticias de Alpaca. Delistados: parcial (ver §5) |
| E02 Trader | Velas consolidadas, volumen real, premarket, contexto de índice (SPY/QQQ), halts y calendario de earnings. Distingue datos **para mirar** de datos **para decidir** | Para mirar: IEX en tiempo real más SIP con 15 min de retraso. Para decidir: SIP histórico. Halts: Nasdaq Trader |
| E03 Estadístico | 2–3 años de barras de 1 minuto consolidadas, ajustadas por corporate actions y con universo point-in-time, todo de **una sola fuente coherente** | SIP histórico de Alpaca (desde 2016) más sus corporate actions |
| E04 Microestructura | NBBO y spread reales. Advierte que IEX supone ~2,5 % del volumen, que los minutos sin barra son normales y que el VWAP de IEX no es consolidado | Spread histórico: cotizaciones SIP de Alpaca con más de 15 min. En tiempo real, no hay NBBO gratuito |
| E05 Datos | Catalizadores fechados (`acceptanceDateTime`), halts y LULD, `updatedBars`, corporate actions, congelado diario de listados | EDGAR, Nasdaq Trader y Alpaca (todo gratuito) |
| E06 Riesgo | Halts, gaps, spread real antes de enviar, tipo EUR/USD con antigüedad máxima, eventos programados. Política *fail-closed* ante una fuente caída o retrasada | Halts: Nasdaq Trader. Spread: cotización IEX en vivo, solo como indicador. Tipo FX: BCE (ya integrado) |
| E07 Arquitectura | Un adaptador por proveedor, un esquema de barra canónico (`feed`, `source`, `available_at`) y almacenamiento columnar para el histórico grande (hoy 645 MB en 120 días) | Es una cuestión de diseño, sin coste de datos |
| E08 IA/NLP | Catalizadores de 8-K (ítem 2.02) y noticias fechadas con un procesamiento determinista que resista la inyección de prompt | EDGAR (gratuito) y noticias Benzinga vía Alpaca |
| E09 Seguridad | Términos de uso compatibles, claves en el secret store, versiones fijadas y **no redistribuir** datos de terceros por el panel público (C07) | Condiciona a todas las fuentes |
| E10 Producto | El operador puede «mirar» gráficos en herramientas gratuitas existentes. QIE no necesita más gráficos, sino datos honestos y etiquetados | — |

## 3. Catálogo propuesto

| Fuente | Qué aporta | Tiempo real | Consolidado | Histórico | Límites y condiciones | Veredicto propuesto |
|---|---|---|---|---|---|---|
| **Alpaca SIP histórico** (`feed=sip`, `end` de al menos 15 min de antigüedad) | Barras, trades y cotizaciones de todas las bolsas | No: 15 min de retraso | **Sí** | Desde 2016 | 200 llamadas/min en el plan gratuito | **ADOPT**: base del experimento B3 y de las features de volumen, VWAP y spread |
| **Alpaca IEX en tiempo real** (ya integrado) | Precio y cotización en vivo de una bolsa | Sí | No (~2,5 % del volumen) | — | 30 símbolos por websocket | **KEEP**: solo para vigilancia y como indicador; corregir C11 |
| **Canales del stream de Alpaca: `trades`, `quotes`, `updatedBars` y `statuses`** (halts y LULD) | Correcciones de barras por operaciones tardías y estados de negociación | Sí | No | — | Mismo websocket, sin coste | **ADOPT** (E05): base para resolver QIE-AUD-500 y 503; fuente preferente de halts |
| **Tiingo IEX (plan gratuito)** | Top-of-book y última operación de IEX; intradía desde agosto de 2017 | Sí, pero solo IEX | No | Desde 2017 | 50 peticiones/hora, 1.000/día; uso interno, redistribución prohibida | **TRIAL** (E05): solo para validar cruzadamente el IEX de Alpaca; no añade cobertura |
| **Alpaca corporate actions** | Splits y dividendos para ajustar | — | — | Sí | Plan gratuito | **ADOPT** |
| **Noticias Alpaca/Benzinga** | Titulares por símbolo, REST y websocket | Sí (websocket) | — | Desde 2015, ~130 artículos/día | Su gratuidad nació como beta; hay que verificar las condiciones actuales | **TRIAL**: candidata a catalizador. Texto no confiable (inyección) |
| **SEC EDGAR** (submissions con `acceptanceDateTime`) | 8-K ítem 2.02 (resultados) y otros eventos fechados | Casi (minutos) | — | Completo | 10 peticiones/s y User-Agent obligatorio (fair access) | **ADOPT**: fuente primaria de catalizador point-in-time |
| **Nasdaq Trader – Trade Halt RSS** | Halts y pausas de valores Nasdaq y de otras bolsas | Se actualiza cada minuto | — | Por fecha (`haltdate`) | No consultar más de 1 vez/min; términos propios que restringen modificar o combinar el feed | **ADOPT como respaldo**: E05 prefiere los halts del canal `statuses` de Alpaca; el RSS sirve de contraste y de histórico por fecha. Usar también el directorio de símbolos, congelado cada día, para un universo point-in-time |
| **Finnhub (plan gratuito)** | Cotizaciones y trades en tiempo real, noticias, calendario de earnings | Sí (websocket de 50 símbolos) | **Desconocido**: hay que medirlo | Limitado | 60 llamadas/min; solo uso personal no comercial | **TRIAL**: E05 limita su uso a contrastar el calendario de resultados frente a los 8-K 2.02 de EDGAR. Para precios, no adoptar sin verificar de qué bolsa salen los datos y la licencia (experimento X2) |
| **Databento** (créditos de bienvenida) | Datos de mercado institucionales | — | Sí | Profundo | 125 USD en créditos, solo para histórico, caducan a los 6 meses, piden tarjeta | **TRIAL puntual**: validar una muestra del SIP de Alpaca y los delistados. Sin dependencia continua |
| **IEX HIST** | TOPS/DEEP tick a tick de IEX | No (T+1) | No | Últimos 12 meses | Ficheros pcap de varios GB, sin ajustar | **INVESTIGATE**: solo si se investiga microestructura; no aporta al objetivo actual |
| **Massive (antes Polygon), plan gratuito** | Barras de fin de día | No | — | 2 años | 5 llamadas/min | **REJECT**: inferior a Alpaca |
| **Alpha Vantage, plan gratuito** | Indicadores y series | No (retraso) | — | Variable | ~25 peticiones/día | **REJECT** |
| **Yahoo / yfinance, Stooq** (heredados) | Precios diarios e intradía | Variable | Variable | Variable | API no oficial; términos incompatibles con un uso automatizado (E05) | **REJECT** y retirar del código heredado |
| **TradingView** (web) | Gráficos para mirar | — | — | — | Uso humano en su web; no integrar ni hacer scraping | **USAR FUERA DE QIE** para mirar (E10) |

## 4. Respuesta directa

1. **Para aprender y certificar (histórico):** no hace falta otra fuente. Hay que pedir a Alpaca `feed=sip`. Hoy QIE no lo hace: el adaptador histórico rechaza cualquier petición que no sea `feed=iex` con barras de 5 minutos (`qie-research/alpaca_adapter.py:134`). Eso da diez años de barras consolidadas gratuitas. Es el cambio de mayor valor y coste cero.
2. **Para ver gráficos en vivo mejores:**
   - El panel de QIE puede combinar IEX en tiempo real (etiquetado «IEX, ~2,5 % del volumen») con las velas SIP consolidadas hasta hace 15 minutos (etiquetadas «consolidado, 15 min de retraso»). Así el operador ve cuándo divergen.
   - Para mirar en directo, una web gratuita como TradingView sirve sin integrarla.
3. **Tiempo real consolidado de verdad:** no existe gratis y de forma legal. Las opciones son:
   - **Finnhub** como prueba, sin saber todavía si es consolidado.
   - **Pagar Algo Trader Plus** (99 USD/mes). Choca con la política de 0 EUR, así que es una decisión del propietario. Solo se justifica si B3 demuestra una ventaja que dependa del tiempo real consolidado.
4. **Ampliar el stream de Alpaca que ya existe** con los canales `updatedBars` y `statuses` (E05). No cuesta nada y añade correcciones de barras y halts en vivo.
5. **Contexto que falta y es gratuito:** catalizadores de EDGAR, halts de Nasdaq Trader, noticias de Alpaca/Benzinga (en prueba), corporate actions de Alpaca y el BCE (ya integrado).

## 5. Experimentos para demostrar el valor

| ID | Experimento | Coste | Criterio de aceptación |
|---|---|---|---|
| X1 | **Brecha IEX frente a SIP.** Calcular las mismas features (RVOL, VWAP, rango de apertura, señales ORB) sobre `feed=iex` y `feed=sip` en las mismas sesiones históricas | 0 | Si más del 10 % de las señales cambian, o el VWAP diverge más que el stop típico, las decisiones deben basarse solo en SIP histórico y el tiempo real IEX queda como mera vigilancia |
| X2 | **Calidad de Finnhub.** Grabar 20 sesiones de Finnhub en vivo y compararlas, 15 minutos después, con el SIP de Alpaca: cobertura de trades, desviación de precio, huecos y latencia | 0 | Se adopta como segunda fuente en vivo solo si la cobertura de volumen supera claramente a IEX y la desviación es menor que 1 tick en el p95 |
| X3 | **Ablation de catalizadores.** ORB v2 con y sin filtro de catalizador (EDGAR y Benzinga) en B3, con protocolo preregistrado | 0 | Se mantiene el filtro solo si mejora la expectativa neta de forma significativa tras la corrección por múltiples hipótesis |
| X4 | **Survivorship.** Comparar el universo point-in-time construido con Alpaca con una muestra de Databento (créditos) que incluya delistados | 0 (créditos) | Documentar el sesgo; si es material, mantener un congelado diario propio de listados |
| X5 | **Halts.** Registrar el RSS de halts durante 20 sesiones y cruzarlo con los huecos del stream | 0 | El preflight bloquea el 100 % de los símbolos detenidos durante su halt |

## 6. Reglas de integración (E06, E07, E09)

- **Separar «para mirar» de «para decidir».** Solo el SIP histórico y las fuentes fechadas de forma point-in-time entran en la ruta certificable. Los datos en vivo de terceros solo se muestran o se usan para bloquear, nunca para habilitar una operación.
- **Esquema canónico de barra** con `feed`, `source`, `event_time`, `available_at` y `adjustment`. Un adaptador por proveedor. Nunca mezclar fuentes dentro de una misma serie certificada.
- ***Fail-closed*.** Si una fuente de bloqueo (halts, catalizador, tipo FX) cae o se retrasa, el resultado es NO_TRADE, nunca READY.
- **Almacenamiento:** el histórico SIP de 2–3 años no cabe en el diseño actual (645 MB por 120 días). Se propone un formato columnar por día y símbolo. Si añade una dependencia, como pyarrow o duckdb, hay que justificarla en un ADR, porque hoy QIE solo usa la biblioteca estándar.
- **Claves** (Finnhub, EDGAR User-Agent) en el secret store, con versiones fijadas y límites de peticiones respetados con margen.
- **Licencias:** son datos de uso personal. No se deben mostrar datos de terceros en un panel accesible desde Internet (ver C07) sin revisar si eso equivale a redistribución.

## 7. Encaje con la hoja de ruta

| Propuesta | Iniciativa de la hoja de ruta |
|---|---|
| SIP histórico, corporate actions y X1 | B3 (experimento offline) |
| Universo point-in-time y X4 | B4 |
| EDGAR, Benzinga y X3 | B5 |
| Halts y X5 | Preflight (C3) y riesgo (A3) |
| Finnhub (X2) | Fase C, solo si B3 sale positivo |
| Gráficos IEX en vivo más SIP retrasado | F1 |

Nada de esta propuesta justifica adelantar el paper ni cablear el envío antes de cerrar la Fase A.

## Fuentes verificadas por el coordinador

- Alpaca, *About Market Data API*: https://docs.alpaca.markets/docs/about-market-data-api (A)
- Alpaca, página de datos: https://alpaca.markets/data (A)
- Foro de Alpaca, SIP histórico en el plan gratuito: https://forum.alpaca.markets/t/cant-read-spy-minutes/14293 (D, respuesta del soporte)
- Alpaca, noticias históricas: https://docs.alpaca.markets/us/docs/historical-news-data (A)
- Alpaca, noticias en tiempo real: https://alpaca.markets/docs/news-api (A)
- Anuncio de Alpaca News API (beta gratuita): https://www.inkl.com/news/alpaca-benzinga-partner-over-real-time-news-apis-transparent-access-to-markets (C)
- IEX HIST: https://iextrading.com/trading/alerts/2017/014/ e https://iextrading.com/trading/market-data/ (A)
- Nasdaq Trader, Trade Halt RSS: https://nasdaqtrader.com/Trader.aspx?id=TradeHaltRSS y sus términos y condiciones (A)
- Alpaca, FAQ de market data (SIP histórico sin suscripción, IEX ~2,5 %): https://docs.alpaca.markets/us/docs/market-data-faq (A, E05)
- Alpaca, datos de acciones en tiempo real (`updatedBars`, halts y LULD): https://docs.alpaca.markets/docs/real-time-stock-pricing-data (A, E05)
- Tiingo IEX API: https://www.tiingo.com/products/iex-api (B, E05)
- SEC, acceso a EDGAR: https://www.sec.gov/os/accessing-edgar-data (A, E05)
- Alpha Vantage, soporte: https://www.alphavantage.co/support/ (B, E05)
- Finnhub, precios: https://finnhub.io/pricing (A). Límite de websocket de 50 símbolos y restricción a uso personal: https://massive.com/compare/massive-vs-finnhub (C; competidor, pendiente de confirmar en Finnhub)
- Databento, créditos: https://databento.com/docs/faqs/usage-pricing-and-data-credits (A)
- Massive frente a Alpaca: https://massive.com/compare/massive-vs-alpaca (C; competidor)
