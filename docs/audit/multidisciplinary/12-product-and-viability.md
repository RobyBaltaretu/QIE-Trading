# 12 — Producto, frontend y viabilidad operativa (Experto 10)

Experto: E10, director de producto FinTech y especialista en viabilidad operativa.
Baseline: `main` @ `0c8ad5b`, 2026-12-03. Rango de IDs: QIE-AUD-1000 a 1099.
Fragmentos estructurados: `_work/findings-E10.json`, `coverage-E10.json`, `sources-E10.json`, `rules-E10.json`, `score-E10.json`, `summary-E10.md`. Script: `scripts/E10_viability.py` (salida en `/tmp/qie-audit-E10/E10_viability.json`).

## 0. Veredicto

**QIE no es hoy un producto viable para tomar decisiones de inversión, y con su configuración actual no puede llegar a serlo.** El problema no está en el frontend. El frontend es honesto: no inventa PnL, no simula recomendaciones, oculta los datos caducados y tiene el ticket desactivado. El problema es estructural y anterior a la interfaz:

1. **El universo que se observa no se puede operar** (QIE-AUD-1000, P1). Con 1 acción entera y un máximo de 50 EUR por símbolo, solo se pueden operar valores de menos de unos 52-60 USD. SPY, AAPL, MSFT, NVDA y QQQ están muy por encima de ese precio. He reproducido con el propio código que el replay descarta la operación (cantidad 0) y que la tarjeta de recomendación devuelve `SYMBOL_LIMIT_EXCEEDED`. El pipeline de certificación produciría 0 operaciones: el estado `INSUFFICIENT_EVIDENCE` sería permanente, y la captura de disponibilidad (100 observaciones × 5 sesiones por símbolo) se hace sobre activos inútiles.
2. **El programa no tiene potencia estadística ni recorrido económico** (QIE-AUD-1003, P1). El pipeline admite como mucho 1 operación por sesión y estrategia. Con 300 operaciones solo se detectan ventajas de unos 0,11R o más. La revisión de 60 sesiones aporta 60 operaciones como máximo. Aun con una ventaja real, 200 EUR rinden del orden de 2 EUR al año.
3. **El panel "solo local" se publica por el túnel cloudflared de KOGNIT** (QIE-AUD-1002, P1, probable). Esto contradice la independencia que exige el mandato.

**Recomendación de producto:** simplificar en vez de añadir. Congelar el frontend salvo las correcciones de veracidad. Reorientar el universo a valores asequibles o pedir al propietario un nocional mayor **solo en paper**, donde el capital es ficticio y no cuesta nada. Preregistrar 1 o 2 hipótesis con un análisis de potencia y usar el histórico IEX completo antes de seguir invirtiendo en ejecución. **No recomiendo aumentar el capital real**: no resuelve el problema de fondo, que es la falta de una ventaja demostrada.

## 1. Alcance y método

- **Partición primaria, leída línea a línea:** `TerminalApp.tsx` (1-1829), `FunctionalViews.tsx` (1-491), `PrivatePaper.tsx` (1-236), `ReadViews.tsx` (1-108), `BrokerChart.tsx` (1-755), `main.tsx`, `index.html`, `package.json`, `tsconfig.json`, `vite.config.ts`, `qie-frontend/README.md`, `qie-paper/dashboard.py` (1-256) y `dashboard_reads.py` (1-85) como contrato de API, `docs/operations/operator-console.md`, `docs/status/first-paper-readiness.md` y `docs/adr/0004`.
- **CSS revisado por muestreo justificado:** búsquedas de `prefers-reduced-motion`, `prefers-contrast`, `prefers-reduced-transparency` y `backdrop-filter`, y comprobación de que no hay contenido funcional. Son 3.206 líneas de estilos puros.
- **README raíz:** muestreado. Describe day-trader-skill, tal como advierte el brief.
- **Lectura secundaria**, para verificar el contrato de lo que muestra la UI: `runtime.py` (1-161), `performance.py` (10-30 y 185-215), `paper_observation.py` (76-96), `risk_ledger.py` (1-80), `recommendation.py` (150-269), `policy.py` (60-175), `sizing.py` (1-250), `universe.py` (1-128), `backtest.py` (40-70 y 280-350), `replay_pipeline.py` (150-215), `start-local.ps1` (con grep) y `operator_cli.py` (con grep).
- **Integridad de `dist/`:** no se pudo ejecutar `npm install`, así que comparé cadenas. Las 8 rutas de API que usa el src aparecen en el bundle (`/api/bars` no la usa el src ni está en el bundle). También aparecen 15 literales distintivos del src (por ejemplo "PRESUPUESTO · 200 €", "50,00 €", "Cadena verificada al leer", "AVAILABILITY_PAUSED", "El resumen histórico no responde") y los 5 símbolos. `dist/index.html` referencia `index-CFR7jq8B.js` e `index-Ds5hbPgc.css`, que existen. **Conclusión:** el bundle corresponde al src actual con una confianza media-alta. No es una verificación byte a byte.
- **Investigación externa:** WebSearch/WebFetch sobre fuentes de nivel A (Alpaca, SEC, FINRA, AEAT). WebFetch estuvo bloqueado por límite de uso durante una parte de la sesión; las fuentes que no pude abrir están marcadas en `sources-E10.json` con `accessed:false`.
- **Pruebas:** `python3 -I docs/audit/multidisciplinary/scripts/E10_viability.py` (0,07 s, sin red ni credenciales). No he repetido la suite completa.

## 2. Reconstrucción operativa: qué es QIE como producto

**Propuesta de valor declarada.** Un motor de investigación cuantitativa que, con datos gratuitos (Alpaca IEX) y 200 EUR de capital interno, certifique estrategias intradía long-only y produzca recomendaciones trazables que el propietario autoriza una a una en Alpaca Paper.

**Propuesta de valor real a 2026-12-03:**
- Un sistema de control de riesgo y de órdenes (OMS) maduro en lo mecánico.
- Un terminal de solo lectura bien construido.
- Ninguna estrategia certificada y ninguna recomendación.
- Un universo que no puede producirlas.

Hoy su utilidad es la de un laboratorio de ingeniería, no la de una herramienta de decisión.

**Cadena de estados y cómo la representa la UI**

| Estado | ¿Existe en backend? | ¿Lo distingue la UI? | Observación |
|---|---|---|---|
| Investigación | Sí (replay, certificación) | Parcial | "Estrategias" y "Certificación" son textos estáticos; no muestran experimentos ni resultados por estrategia |
| Señal | Sí (`signal_status=CANDIDATE`) | No | No hay endpoint de señales |
| Recomendación | Sí (`RecommendationCard`, con razones NO_TRADE) | No | Siempre "Sin recomendación"; las razones de `build_card` no se publican (QIE-AUD-1005) |
| Estrategia certificada | Sí (gate `strategy_certified`) | Sí, como booleano | Sin la evidencia que lo respalda ni su caducidad |
| Orden autorizada | Sí (permiso + intent en OMS) | Parcial | El blotter muestra el `status` del intent sin explicar el permiso |
| Orden ejecutada | Sí (fills, bracket) | Parcial | `filled_quantity` sin precio ni hora |
| Posición abierta | Sí (Alpaca Paper) | Sí | Solo en el panel privado; el público muestra recuentos |
| Resultado simulado | Sí (performance paper) | **Confusión** | La UI lo llama "PnL realizado" (QIE-AUD-1010) |
| Resultado realizado (dinero real) | No (live prohibido) | — | — |
| Bloqueado | Sí (blockers y razones de riesgo) | Sí, pero en crudo | Códigos internos sin causa ni acción (QIE-AUD-1005) |

**Qué falta para entender por qué QIE recomienda, rechaza o bloquea:**
1. Las tarjetas evaluadas, incluidas las `NO_TRADE`, con sus `reasons`, hashes y caducidad.
2. Para cada gate: qué evidencia falta, con qué umbral y hasta cuándo es válida.
3. El motivo estructural de la abstención; hoy sería "precio por encima del límite por símbolo".
4. El consumo actual de riesgo abierto y de exposición. La UI muestra límites pero no el uso (QIE-AUD-1004).
5. El número de operaciones completadas, el n objetivo y el intervalo de confianza del R medio. Hoy solo se muestran sesiones (QIE-AUD-1007).

## 3. Auditoría del frontend

**Lo que está bien (KEEP):**
- **Sin mocks ni PnL inventado.** Todas las cifras proceden de `/api/*`. Las vistas sin datos muestran estados vacíos explícitos ("No se dibujan datos sintéticos", "No se muestran curvas de equity ni PnL inventados").
- **Los datos caducados se suprimen.** `paper = paperRead.value?.fresh ? … : null` (TerminalApp.tsx:1165). Con umbrales de 90 s con mercado abierto y 360 s con mercado cerrado (paper_observation.py:91-93), las cifras del broker dejan de mostrarse en cuanto caducan. Los avisos de error conservan la última lectura y la etiquetan.
- **Ticket desactivado.** El navegador no envía órdenes. El token de operador se guarda solo en memoria, va en una cabecera y se borra si el servidor responde 401.
- **Separación clara entre capital interno QIE (EUR) y saldo simulado de Alpaca (USD)**, con un texto explícito.
- **El gráfico valida OHLC y el orden temporal**, invalida la serie completa si hay una barra corrupta, filtra la sesión regular en hora de Nueva York y avisa de que IEX es una bolsa y no todo el mercado.
- **Accesibilidad razonable:** skip link, foco al navegar, `aria-*`, tabla alternativa al gráfico y soporte de movimiento reducido, mayor contraste y menor transparencia.

**Defectos (detalle en la sección 4):**
- Límites codificados en duro: "1,00 €", "50,00 €", "PRESUPUESTO · 200 €" y `runtime.py:148-159` (QIE-AUD-1004).
- Indicador de integridad estático (QIE-AUD-1006).
- Progreso de 60 sesiones engañoso (QIE-AUD-1007).
- HTML de respaldo con valores por defecto `20000` y `||60` (QIE-AUD-1008).
- Vocabulario "realizado" aplicado a paper (QIE-AUD-1010).
- Seis vistas con contenido fijo: Oportunidades, Recomendación, Ticket, Estrategias, Certificación y Rendimiento (QIE-AUD-1011).

**Menores, no elevados a hallazgo:**
- El indicador "Actualizado hace Ns" refleja solo `/api/status`. Las demás fuentes tienen sus propios avisos.
- La lista de seguimiento muestra el último cierre histórico con formato de cotización. Está etiquetado "IEX histórico", pero visualmente se lee como un precio en vivo.
- La leyenda "Vol" del gráfico no aclara que es volumen IEX, una fracción del volumen consolidado (la tabla sí lo dice).
- Rango "1D" de 5 minutos: en lunes o festivos puede quedar vacío porque usa las 24 h previas a la última barra.

**Errores y bloqueos.** La experiencia es correcta en lo técnico: avisos por fuente, reintentos, `role=alert` y conservación de la última lectura. Sin embargo, todos los bloqueos se presentan como "Pendiente / Requiere evidencia", sin una acción concreta ni una estimación. El operador no tiene forma de saber que, con el universo actual, el bloqueo nunca se levantará.

## 4. Hallazgos

El formato completo de los 14 hallazgos está en `_work/findings-E10.json`. Este es el resumen:

| ID | Sev. | Estado | Título | Ubicación principal |
|---|---|---|---|---|
| QIE-AUD-1000 | **P1** | confirmado | Universo observado inoperable con 1 acción entera y ≤50 EUR por símbolo; replay y tarjeta lo descartan | recommendation.py:209-210; replay_pipeline.py:187-209; backtest.py:329-342; research_supervisor.py:16 |
| QIE-AUD-1001 | P2 | confirmado | Unidades distintas en replay (1 USD/50 USD, comisiones en bps sin mínimo por orden) y en paper (1 EUR/50 EUR, redondeo al céntimo) | replay_pipeline.py:202,207-208; backtest.py:280-296 |
| QIE-AUD-1002 | **P1** | probable | Panel "local-only" publicado por el túnel cloudflared de KOGNIT; endpoints sin autenticación | start-local.ps1:1-2,31; frontend README:13 |
| QIE-AUD-1003 | **P1** | probable | Programa sin potencia estadística ni recorrido económico con 200 EUR | replay_pipeline.py:187-191; recommendation.py:197 |
| QIE-AUD-1004 | P2 | confirmado | Límites codificados en duro y duplicados; sin uso actual de riesgo ni exposición | runtime.py:148-159; TerminalApp.tsx:930,1021 |
| QIE-AUD-1005 | P2 | confirmado | Sin explicabilidad: no hay tarjetas, razones NO_TRADE ni métricas de performance en la API | FunctionalViews.tsx:197-309; dashboard.py:126-205 |
| QIE-AUD-1006 | P2 | confirmado | "Cadena verificada al leer" estático | TerminalApp.tsx:1272-1276 |
| QIE-AUD-1007 | P2 | confirmado | Progreso por sesiones (incluye NO_TRADE) sin operaciones | performance.py:191-192; FunctionalViews.tsx:445-477 |
| QIE-AUD-1008 | P3 | confirmado | HTML de respaldo: `capital_minor‖20000`, `remaining‖60`, 0,00 € inventados | dashboard.py:58-59 |
| QIE-AUD-1009 | P2 | confirmado | `require_fractionable=True` contradice la operativa con acción entera | policy.py:103,169; universe.py:95 |
| QIE-AUD-1010 | P2 | confirmado | Resultado simulado presentado como "realizado"; sin aviso de los límites de Alpaca Paper | PrivatePaper.tsx; FunctionalViews.tsx:479-486 |
| QIE-AUD-1011 | P2 | confirmado | Sobreproducto: 18 vistas, 6 de ellas estáticas, sin núcleo cuantitativo demostrado | TerminalApp.tsx:135-200; FunctionalViews.tsx |
| QIE-AUD-1012 | P3 | confirmado | Puerto 49153 en la documentación frente a 8765 en el código | operator-console.md:96; operator_cli.py:259 |
| QIE-AUD-1013 | P3 | probable | Sin exportación fiscal en EUR ni tratamiento de la regla de los dos meses (solo relevante si algún día hay live) | performance.py; ecb_fx.py |

### QIE-AUD-1000: detalle de la reproducción

Salida de `E10_viability.py`, sección A (FX de 0,862 EUR/USD; replay con el `CostModel("0","1","2","0.03","0")` y `ExecutionAssumptions(1,0,"1")` exactos de `replay_pipeline.py:207-208`):

| Precio USD | Replay (outcome, cantidad) | Tarjeta `build_card` |
|---|---|---|
| 10 | COMPLETED, 5 | READY_FOR_OWNER_PAPER_APPROVAL |
| 40 | COMPLETED, 1 | READY |
| 50 | COMPLETED, 1 | READY |
| 57 | **ABSTAIN INSUFFICIENT_RISK_BUDGET, 0** | READY (incoherencia research/paper, QIE-AUD-1001) |
| 60 | ABSTAIN, 0 | **NO_TRADE SYMBOL_LIMIT_EXCEEDED** |
| 100 / 200 / 600 | ABSTAIN, 0 | NO_TRADE (SYMBOL_LIMIT_EXCEEDED, y RISK_LIMIT a partir de 200) |

Precio máximo para 1 acción con tope de 50 EUR: 52,5 / 55 / 58 / 60 USD para EUR/USD de 1,05 / 1,10 / 1,16 / 1,20.

**Agravante.** `replay_pipeline._one_series` elige el candidato más temprano de cada sesión **antes** de comprobar si es asequible, y solo registra los trades `COMPLETED`. Un candidato temprano inasequible anula la sesión entera en silencio. Con SPY como benchmark (excluido) y AAPL, MSFT, NVDA y QQQ como candidatos, el resultado son 0 operaciones.

**Limitación.** Los precios de los cinco símbolos no están en el repositorio. Me baso en el conocimiento general del mercado en 2025-2026, en el que todos cotizan muy por encima de 58 USD, sin haber descargado una cotización.

## 5. Estudio de viabilidad económica (encargo §7)

Los escenarios de este apartado son **hipotéticos y están separados del capital autorizado**, que sigue siendo 200 EUR. Para cada escenario, los límites se escalan en proporción a la política aprobada: 0,5 % de riesgo por operación, 25 % por símbolo y acción entera.

**Supuestos del modelo** (todos visibles en el script):
- EUR/USD de 1,16.
- Medio spread de 1 céntimo por lado.
- Slippage de 2 bps por lado (el valor por defecto del pipeline).
- Tasas: FINRA TAF de 0,000166 USD por acción en ventas y SEC Section 31 de 20,60 USD por millón desde el 2026-04-04, redondeadas al céntimo como hace Alpaca, más 0,01 USD conservador por CAT.
- Stop del 1 %.
- 126 operaciones al año, es decir, 0,5 por sesión. Es optimista dado el tope de 1 operación por sesión y estrategia.

| Escenario | Riesgo/op | Tope por símbolo | Precio máx. 1 acción | Acción de 40 USD: acciones / % del presupuesto de riesgo usado / coste en R | Megacap de 150 USD | EUR por operación con ventaja neta de +0,05R | EUR/año (126 ops, antes de impuestos y FX) |
|---|---|---|---|---|---|---|---|
| **200 EUR (autorizado)** | 1 € | 50 € | **58 USD** | 1 / 34 % / **0,14R** | no operable | 0,017 € | **≈2 €** |
| 500 EUR | 2,5 € | 125 € | 145 USD | 3 / 41 % / 0,107R | no operable | 0,05 € | ≈6,5 € |
| 1.000 EUR | 5 € | 250 € | 290 USD | 7 / 48 % / 0,097R | 1 acc., 0,067R | 0,12 € | ≈15 € |
| 5.000 EUR | 25 € | 1.250 € | 1.450 USD | 36 / 50 % / 0,093R | 9 acc., 0,056R | 0,62 € | ≈78 € |
| 10.000 EUR | 50 € | 2.500 € | 2.900 USD | 72 / 50 % / 0,093R | 19 acc., 0,056R | 1,24 € | ≈156 € |

**Lectura de la tabla:**
- **El coste en R depende casi solo de la relación entre spread y slippage y la distancia del stop, no del capital.** Con más capital baja de 0,14R a unos 0,09R porque se diluye el mínimo de tasas por orden. Ninguna cifra de capital crea ventaja.
- **Más capital resuelve un único problema real: la granularidad.** Permite operar megacaps y usar todo el presupuesto de riesgo. Eso también se consigue **sin dinero real**, con un nocional mayor solo en paper.
- **Con 10.000 EUR y sin ventaja, las pérdidas se multiplican por 50**, con el mismo coste en R. Una conversión EUR→USD de entre el 0,5 % y el 1,5 % al depositar (y otra al retirar) costaría 50-150 EUR, el equivalente a un año entero de beneficio con +0,05R. Este coste es un supuesto: la página de Alpaca consultada solo dice que se depositan USD, vía Rapyd o transferencia, y no publica el coste.
- **Conclusión: no aumentar el capital real.** El capital solo tiene sentido después de que exista una ventaja certificada, con potencia estadística suficiente y confirmada fuera de muestra y en paper.

**Tamaño muestral y tiempo** (secciones C y D del script):

| Supuesto | Valor |
|---|---|
| Semiancho unilateral al 95 % del R medio (σ=1,2) | n=60: 0,255R · n=180: 0,147R · **n=300: 0,114R** · n=1.000: 0,062R |
| n para detectar 0,05R (σ=1,2) | 1.559 (potencia 50 %) / 3.562 (potencia 80 %) |
| n para detectar 0,10R | 390 / 891 |
| n para detectar 0,20R | 98 / 223 |
| Sesiones hasta 300 operaciones a 1 / 0,5 / 0,25 / 0,1 por sesión | 300 / 600 / 1.200 / 3.000 (1,2 / 2,4 / 4,8 / 11,9 años) |

**Implicaciones:**
- La revisión de 60 sesiones **no puede** validar nada: aporta 60 operaciones como máximo por estrategia.
- La única vía rápida es el histórico. Hay que verificar cuántos años de barras IEX de 5 minutos ofrece el plan gratuito; no lo he comprobado.

**Otras limitaciones estructurales:**
- **IEX es una sola bolsa:** volumen parcial y cotizaciones que no son el NBBO, mientras que el simulador de Alpaca Paper ejecuta contra el NBBO.
- **Costes:** infraestructura 0 EUR en efectivo, porque se ejecuta en el PC Windows del usuario. Pero el sistema necesita sesión de Windows abierta, DPAPI del mismo usuario y PC encendido en horario de Nueva York (15:30-22:00 en España). El mantenimiento son horas del propietario; no las he monetizado.
- **Dependencias externas:** Alpaca (datos, paper y calendario), BCE (FX), cloudflared y Windows.

## 6. Normativa aplicable al uso personal desde España

Solo se tratan las obligaciones aplicables a un particular; no se aplican requisitos institucionales.

- **Broker.** Las cuentas directas de Alpaca las presta Alpaca Securities LLC, miembro de FINRA/SIPC. La página "countries Alpaca is available" no lista países y remite a soporte, así que la disponibilidad para residentes en España **no está verificada**. En julio de 2026 Alpaca completó el pasaporte MiFID II a 29 países del EEE desde WealthKernel Spain, A.V., S.L.U., autorizada por la CNMV con el n.º 328. El comunicado está orientado a B2B (fintechs y entidades) y no describe acceso minorista directo. **Implicación:** el paper actual no requiere nada, pero para un eventual uso real habría que confirmar con qué entidad y bajo qué régimen (SIPC o MiFID/FOGAIN) se abre la cuenta. No he consultado el registro ni las advertencias de la CNMV: queda pendiente.
- **Regla PDT.** El FINRA Regulatory Notice 26-10 sustituye las normas de day trading de la Rule 4210 por estándares de margen intradía, **elimina el mínimo de 25.000 USD**, entra en vigor el 2026-06-04 y permite una implantación escalonada hasta el 2027-10-20. Alpaca indica un periodo transitorio de 12 meses en el que cada firma puede aplicar las reglas antiguas o las nuevas; no dice cuál aplica hoy a cada cuenta. Esto es relevante porque QIE es intradía sin overnight: **cada operación es un day trade**. Con la PDT antigua, una cuenta de margen de menos de 25.000 USD quedaría limitada a 3 day trades cada 5 días. En paper (100.000 USD por defecto) no aplica, lo que añade otra diferencia entre paper y live.
- **W-8BEN.** Se exige a no residentes para documentar su condición y aplicar el convenio. QIE no mantiene posiciones overnight, así que no cobra dividendos. No he abierto la fuente del IRS para verificar los tipos del convenio.
- **IRPF.**
  - Las ganancias y pérdidas por transmisión de acciones se integran en la base del ahorro. La Ley 7/2024 eleva el tramo superior al 30 % a partir de 300.000 EUR desde 2025; la escala completa no la he verificado en el BOE.
  - **Regla de los dos meses:** no se computan las pérdidas si se adquieren valores homogéneos en los dos meses anteriores o posteriores a la venta. La pérdida se integra cuando se transmiten los valores recomprados. **Una estrategia intradía repetida sobre 25 símbolos o menos difiere la mayoría de las pérdidas.**
  - El broker extranjero no emite informe fiscal español: habría que declarar manualmente cientos de operaciones valoradas en EUR (QIE-AUD-1013).
- **Modelos 720 y 721.** El 720 solo obliga si el bloque de valores o cuentas en el extranjero supera 50.000 EUR (los ejemplos de las FAQ de la AEAT aplican ese umbral). Ningún escenario de 200 a 10.000 EUR lo alcanza, salvo que haya otros activos en el extranjero. El 721 es para criptoactivos: no aplica.

## 7. Paper frente a live

Según la documentación de Alpaca Paper:
- Las órdenes se casan contra el NBBO.
- Hay fills parciales aleatorios en el 10 % de los casos.
- **No se modelan** el slippage por latencia, el impacto de mercado, la posición en la cola de las órdenes limit, la mejora de precio ni las tasas regulatorias.
- No se comprueba el tamaño contra la profundidad del NBBO ni se simulan dividendos.
- Las cuentas solo de paper tienen derecho únicamente a datos IEX.

Para un bracket con entrada limit, la ausencia de cola **sobreestima los fills favorables**. A esto se suman la PDT, la conversión de divisa y la fiscalidad, que paper no refleja. La revisión de 60 sesiones debe aplicar un recorte de costes y nunca presentar el PnL de paper como "realizado".

## 8. Comparación con herramientas profesionales (sin copiar funciones inútiles)

- **QuantConnect/LEAN o Backtrader:** modelos de fill, comisiones y slippage configurables, informes de backtest y paper con el mismo motor. *Vale la pena copiar* la paridad entre el motor de investigación y el de paper, y un informe estándar de distribución de R con IC.
- **TradingView:** gráficos. QIE ya tiene más gráfico del que necesita. *No vale la pena copiar* más indicadores ni dibujo.
- **Bloomberg u otros terminales:** densidad de datos en tiempo real. Irrelevante sin datos SIP ni ventaja.
- **Registros de decisiones (decision journals) de fondos sistemáticos:** lo que más falta en QIE. Una lista de decisiones con su razón, su evidencia y su resultado.

## 9. ¿Más funcionalidades o simplificar?

**Simplificar y demostrar primero el núcleo cuantitativo.** Orden de trabajo propuesto:
1. **Universo asequible:** precio máximo derivado del tope por símbolo y del FX, sin `require_fractionable`, preregistrado (QIE-AUD-1000 y 1009).
2. **Coherencia entre replay y paper** en unidades y costes mínimos por orden (QIE-AUD-1001).
3. **Plan de potencia estadística** y uso del histórico IEX completo (QIE-AUD-1003).
4. **Veracidad del panel** (QIE-AUD-1004 a 1008 y 1010), con un endpoint de decisiones y razones (QIE-AUD-1005).
5. **Separar el acceso remoto de KOGNIT** (QIE-AUD-1002).
6. **Congelar las nuevas vistas** hasta que exista un QUANT_GATE_PASS real (QIE-AUD-1011).

**Imprescindible (KEEP):** gates fail-closed, ticket desactivado, separación EUR/USD, supresión de datos caducados, panel privado autenticado.

**Innecesario por ahora:**
- Gráfico avanzado: pantalla completa, zoom, 1 año diario.
- Estética "liquid glass".
- Las seis vistas estáticas, que deberían fusionarse en una sola vista "Decisiones y evidencia".

## 10. Recomendaciones KEEP / IMPROVE / …

Ver `_work/rules-E10.json`. Las principales:
- **REPLACE:** universo de observación SPY, AAPL, MSFT, NVDA y QQQ.
- **IMPROVE:** tope por símbolo con acción entera (derivar un precio máximo); comparación de replay con 1 USD/50 USD; `require_fractionable`; límites de riesgo en el panel; progreso de 60 sesiones; gate de 300 operaciones (añadir potencia).
- **REMOVE:** HTML legado con valores por defecto.
- **INVESTIGATE:** túnel cloudflared compartido.
- **KEEP:** supresión de datos caducados, ticket desactivado, token de operador en memoria.

## 11. Respuestas a las preguntas del mandato desde el perfil de producto

- **¿Sistema correcto? (P1):** no en su configuración actual. El universo y las restricciones de capital son incompatibles entre sí.
- **¿Es viable la configuración de 200 EUR y coste externo cero? (P9):** como laboratorio paper, sí, si se cambia el universo. Como fuente de rendimiento, no.
- **¿Qué funcionalidades sobran? (P12) ¿Hay sobreingeniería? (P13):** sobra superficie de UI; sí, en el frontend respecto al estado cuantitativo.
- **¿Qué evidencia falta? (P16):** operaciones completadas en histórico con un universo operable, un análisis de potencia y paridad entre replay y paper.

## 12. Incertidumbres residuales

- Precios exactos de los cinco símbolos (no descargados).
- Disponibilidad de Alpaca para residentes en España y costes de depósito y cambio (no publicados en las páginas consultadas).
- Regla que aplica hoy Alpaca durante la transición PDT.
- Configuración real del túnel y existencia de Cloudflare Access.
- Años de histórico IEX de 5 minutos disponibles en el plan gratuito.
- Frecuencia real de señales ejecutables y σ de R.
- Escala completa del ahorro de 2025 en el BOE.
- Registro y advertencias de la CNMV (no consultados).
