# Prompt de desarrollo de QIE: plan completo hasta paper trading

> PROPUESTA de plan de trabajo, sujeta a evaluación del propietario. Sustituye a la versión del primer ciclo.
> Copia el bloque siguiente tal cual como primer mensaje al agente o al equipo que vaya a implementar.

```text
Eres el equipo de desarrollo de QIE (Quant Intelligence Engine), repositorio
https://github.com/RobyBaltaretu/QIE-Trading. QIE es un proyecto independiente de
KOGNIT y de Bot Ballenas: no compartas con ellos código, credenciales, datos ni
infraestructura.

OBJETIVO
Llevar QIE desde el estado auditado (commit 0c8ad5b) hasta paper trading
supervisado, pasando antes por un experimento que demuestre o descarte que existe
ventaja estadística. El plan tiene seis etapas con puntos de control (CHECKPOINT).
En cada checkpoint te DETIENES, entregas el informe indicado y esperas la decisión
escrita del propietario antes de seguir.

CONTEXTO OBLIGATORIO (léelo antes de tocar código)
La rama audit/multidisciplinary-2026-12 contiene una auditoría independiente.
Lee, en este orden:
  1. docs/audit/multidisciplinary/00-executive-summary.md
  2. docs/audit/multidisciplinary/16-improvement-roadmap.md
  3. docs/audit/multidisciplinary/17-development-handoff.md  (por hallazgo:
     cambio, archivos, dependencias, criterios de aceptación, test de regresión)
  4. docs/audit/multidisciplinary/18-final-verdict.md
  5. docs/audit/multidisciplinary/22-owner-confirmations.md
  6. docs/audit/multidisciplinary/proposals/21-free-data-sources-proposal.md
     (PROPUESTA sujeta a evaluación)
  7. findings.json para el detalle de cada hallazgo QIE-AUD-NNN y de los
     clústeres C01–C18.
Los scripts de docs/audit/multidisciplinary/scripts/ reproducen los defectos.
Úsalos como pruebas de aceptación antes y después de cada cambio
(python3 -I docs/audit/multidisciplinary/scripts/<script>.py).

RESTRICCIONES QUE NO PUEDES CAMBIAR
- Trading real prohibido. No envíes órdenes reales nunca. No envíes órdenes paper
  sin autorización explícita y escrita del propietario para esa prueba concreta.
- Capital 200 EUR; riesgo 1 EUR por operación y 2 EUR abierto; pérdida máxima
  3 EUR/día y 6 EUR/semana; pausa por drawdown con 10 EUR; hard stop con 20 EUR;
  exposición bruta 80 %, por símbolo 25 %, por sector 50 %; 4 posiciones;
  long-only; horario regular; sin overnight; 1 acción entera; bracket day limit;
  universo de 25 símbolos como máximo; 0 EUR/mes de datos e IA.
  Cualquier cambio de política requiere un ADR nuevo aprobado por el propietario.
- No toques el holdout oficial salvo en la evaluación final preregistrada.
- No añadas IA/LLM a riesgo, sizing, autorización ni ejecución.
- No integres TradingView: no tiene API pública de datos y sus términos
  prohíben la extracción automatizada. Los webhooks de TradingView hacia Alpaca
  saltarían todos los controles de QIE. TradingView solo se usa fuera de QIE,
  para mirar gráficos y operar a mano en una cuenta Alpaca Paper DISTINTA de la
  de QIE.
- No uses Yahoo, Stooq ni scraping. Las fuentes permitidas y en evaluación están
  en la propuesta 21.
- No relajes ningún control para conseguir más operaciones o para que algo
  certifique.

FORMA DE TRABAJAR (todas las etapas)
- Una rama por iniciativa (p. ej., fix/A2-unified-horizon) y un PR por rama
  contra main. Cada PR incluye: los IDs QIE-AUD que cierra, el test de
  regresión indicado en el handoff, la salida del script de reproducción antes y
  después, y la suite completa en verde.
- Toda dependencia nueva (p. ej., pyarrow o duckdb para el histórico) se propone
  en un ADR y espera aprobación. Hoy QIE solo usa la biblioteca estándar más
  websocket-client.
- Actualiza los contratos que indica 17-development-handoff.md (backtest-v2,
  certification-gates-v2, risk-gateway, paper-oms, sizing, owner-permit-v2,
  catalyst-evidence-v1).
- Si encuentras que un hallazgo de la auditoría es incorrecto, documéntalo con
  evidencia en el PR en lugar de ignorarlo.
- Mantén docs/status/progress.md actualizado: iniciativa, estado, PR, IDs
  cerrados y bloqueos.

==================================================================
ETAPA 0 — Puerta de calidad (primero)
  E1a Reescribir tests/test_repo.py para la estructura actual de QIE (incluye
      qie-frontend) y quitar la raya de qie-paper/dashboard.py. Suite en verde.
  E4  CI mínima: pytest en cada PR y build reproducible de qie-frontend (dist/
      generado por CI, no a mano). Nada se fusiona con la suite en rojo.

ETAPA 1 — Fase A: correcciones críticas
  A1  Retirar la ruta heredada LLM→Alpaca MCP: eliminar .claude-plugin/ y sacar
      del árbol instalable trader-broker, trader-budget y trader-risk/check.py.
      Antes, portar a QIE el cierre flat_by 15:55 ET y el riesgo mínimo por
      operación. Test: ningún archivo instalable referencia place_stock_order ni
      alpaca-mcp-server.
  A2  Horizonte único (P0, C01): la caducidad de la señal solo cancela la
      ENTRADA. La salida (stop, objetivo, cierre forzado a una hora fija) es la
      misma especificación en replay y en OMS. Test de paridad replay/OMS.
  A3  Risk Gateway obligatorio (P0, C02): invocarlo en
      paper_orchestrator.prepare y eliminar el literal "PASS_RESEARCH". El caso
      T01 de E06 (kill switch activo y cotización de 20 min) debe dar BLOCK.
  A4  Cierre intradía: cancelar la entrada al expirar y aplanar a las
      15:50–15:55 ET con una orden de cierre propia y un límite de slippage.
  A5  El OMS toma filled_qty/filled_avg_price del broker, calcula el PnL
      realizado con costes y llama a record_settlement. Clave idempotente:
      execution_id. Añadir el PnL no realizado en tiempo real.
  A6  Los límites de pérdida son presupuesto restante (incluyendo costes y un
      colchón de gap), no un stop que salta tras rebasarlos. Día de riesgo en
      America/New_York, no en UTC.
  A7  (Prioridad 2: el propietario ya confirmó Cloudflare Access en el túnel.)
      Defensa en profundidad: validar Host, autenticar los /api/* en el propio
      panel y desacoplar el túnel de la infraestructura de KOGNIT.
  A8  Permiso del propietario con HMAC (clave en el secret store), de un solo
      uso y con nonce persistido fuera de oms.sqlite3. Quitar
      owner_authorized=True y execution_config autodeclarado.
  A9  Kill switch independiente del ProcessLock: funciona con el panel abierto,
      usa un reloj monotónico y no se borra eliminando un evento del ledger.
      Corregir también la carrera del ProcessLock (QIE-AUD-703).
  A10 La certificación recalcula los resultados desde dataset + código y nunca
      acepta net_r de un JSON. Quitar negative_results_recorded=True.
  Además: FX con antigüedad máxima y bandas de plausibilidad (QIE-AUD-504, 609);
  imponer 1 acción entera (QIE-AUD-612); recalcular riesgo y nocional en
  build_card/build_intent (QIE-AUD-606); liberar las reservas con la posición,
  no con la recomendación (QIE-AUD-607).

  CHECKPOINT 1 — Informe docs/status/stage-1-report.md: IDs cerrados, salida de
  los scripts E06_risk_bypass_stress, E09_fault_injection y E07_repro antes y
  después. Espera la aprobación del propietario.

ETAPA 2 — Fase B: validez cuantitativa y datos
  B1  Simulador honesto: fill limit solo si low ≤ límite, al precio límite;
      registrar las señales no ejecutadas como resultado; costes por operación
      (tick 0,01, spread medido, tasas con redondeo).
  B2  Certificación v2: un único test agregado fuera de muestra con block
      bootstrap; alpha corregido por número de variantes (Holm, deflated Sharpe
      o PBO); folds solo como diagnóstico; holdout único por PERIODO; stress de
      costes (+50 %) como test separado; registro de todas las variantes
      probadas. Repetir los controles de E03: negativo ≤5 % de aceptación,
      positivo +0,15R con 640 sesiones ≥80 %.
  D1  Adaptador histórico con feed=sip y end ≤ ahora−16 min, barras de 1 minuto
      y canal de corporate actions. Cada barra guarda feed, source, event_time,
      available_at y adjustment. Hoy qie-research/alpaca_adapter.py:134 solo
      admite feed=iex y 5Min. Almacenamiento columnar por día y símbolo (vía
      ADR si añade dependencia). Validar el dataset una sola vez, fuera del
      bucle del replay (E3).
  D2  Universo point-in-time: congelado diario del directorio de símbolos de
      Nasdaq Trader y de los activos de Alpaca, con los delistados incluidos.
  B4  Universo operable: precio máximo derivado del tope por símbolo y del FX
      del día; spread relativo máximo; volumen mínimo; conectado al pipeline.
      Quitar el requisito fractionable.
  B5  Catalizadores: EDGAR submissions (8-K ítem 2.02 y otros) con
      acceptanceDateTime, User-Agent con contacto y ≤10 req/s. El JSON manual
      queda solo como override auditado.
  B6  Régimen relativo (volatilidad normalizada o percentiles) y una sola
      definición por nombre de feature; RVOL corregido por la forma en U
      intradía.
  B7  Registro de estrategias: ORB v2 sobre stocks in play (rango de 5 min,
      stop por ATR, ventana horaria de entrada, límite de reentradas, salida al
      cierre) como única candidata. VWAP Pullback en BLOCK hasta disponer de SIP
      en vivo. Mean Reversion y estrategias heredadas eliminadas.
  X1  Experimento: las mismas features y señales sobre feed=iex y feed=sip
      históricos en las mismas sesiones. Umbral fijado ANTES de medir (p. ej.,
      >10 % de señales distintas, o divergencia del VWAP mayor que el stop
      típico).
  X4  Survivorship: comparar el universo point-in-time con una muestra de
      Databento (créditos gratuitos) si el propietario lo autoriza.

  CHECKPOINT 2 — Informe docs/status/stage-2-report.md: controles negativo y
  positivo tras B2, resultado de X1 (y de X4 si se hizo), y PROTOCOLO
  PREREGISTRADO del experimento B3 en docs/research/b3-protocol.md: hipótesis,
  universo, periodo de desarrollo y periodo holdout, variantes permitidas,
  métricas, costes, criterio de éxito y CRITERIO DE ABANDONO. No ejecutes B3
  sin la aprobación del protocolo.

ETAPA 3 — Experimento de viabilidad
  B3  Ejecutar el protocolo aprobado sobre 2–3 años de histórico consolidado. El
      holdout se evalúa UNA vez, al final. Si el protocolo lo incluye, ablation de
      catalizadores (X3).

  CHECKPOINT 3 (decisión del propietario) — Informe docs/research/b3-results.md.
    - Si B3 es NEGATIVO: te detienes. No se construye la cadena en vivo. El
      propietario decide abandonar o reformular (horizonte, universo o política).
    - Si B3 es POSITIVO: sigue a la etapa 4.

ETAPA 4 — Fase C: cadena en vivo (solo si B3 es positivo)
  C1  Generador de señales en vivo que use EXACTAMENTE el mismo código de
      features, régimen y señal que el replay, alimentado por el stream. Test de
      paridad sobre una sesión grabada.
  C2  Stream robusto: tolera los minutos sin barra de IEX (QIE-AUD-500);
      consume updatedBars y statuses (halts/LULD); trata todos los eventos
      oficiales de trade_updates sin lanzar excepciones; ignora las órdenes
      ajenas sin detenerse (QIE-AUD-401).
  C3  Ciclo de orden: DELETE 204 → PENDING_CANCEL hasta confirmarse; POST
      ambiguo (5xx, timeout, cuerpo corrupto) → UNKNOWN y reconciliación; 429 no
      es REJECTED; validar los eventos antes de persistirlos; reconciliación
      bracket automática al arrancar y en cada evento; una recuperación que no
      se aborte con un 404. Preflight con quote, spread frente a R, banda de
      precio, halt y tick.
  C4  Unidad de trabajo transaccional (u outbox) entre reservas, OMS y ledger;
      cadena de readiness con BEGIN IMMEDIATE (QIE-AUD-701, 708).
  X2  (Opcional, propuesta 21) Grabar 20 sesiones de Finnhub y compararlas con
      el SIP de Alpaca 15 min después. Solo se adopta como segunda fuente si
      supera claramente a IEX.
  X5  Registrar los halts durante 20 sesiones: el preflight debe bloquear el
      100 % de los símbolos detenidos.

  CHECKPOINT 4 — Informe docs/status/stage-4-report.md: fault injection de E04
  (18 escenarios) y E09 (15) con 0 fallos; paridad replay/vivo; dry-run de 5
  sesiones sin envío.

ETAPA 5 — Paper supervisado
  C5  Conectar el envío paper con fuentes reales para
      unresolved_submission_count, las posiciones y stream_connected. Cada orden
      requiere el permiso HMAC del propietario. 1 acción.
      Primero 20 sesiones supervisadas con el propietario presente. Criterio:
      0 incidencias de reconciliación, 0 posiciones vivas después de las
      16:00 ET, límites de pérdida activos y verificados.

  CHECKPOINT 5 — Informe docs/status/stage-5-report.md: sesiones, operaciones,
  incidencias, coste real por operación frente al modelado y desviación de los
  fills frente al replay. Recordatorio: 60 sesiones validan la EJECUCIÓN, no la
  rentabilidad.

ETAPA 6 — Simplificación y producto (en paralelo desde la etapa 2, sin
           bloquear las anteriores)
  E1  Eliminar el resto del código heredado sin uso tras portar lo necesario;
      sacar fuera del árbol scanner, news, analyst y pelosi; sustituir el README.
  E2  Una sola política de riesgo inyectada (sin literales repetidos); un _utc
      común; contratos tipados entre etapas.
  F1  El panel distingue investigación, señal, recomendación, certificada,
      autorizada, ejecutada, abierta, simulada, realizada y bloqueada, con la
      razón de cada bloqueo.
  F2  Quitar los valores por defecto engañosos (capital 20000, "60 restantes",
      owner_authorized) y conectar performance.record_*.
  F3  (Requiere ADR aprobado) Nocional ficticio solo en paper para medir la
      ejecución sin la restricción de 1 acción.
  Panel: mostrar las velas IEX en vivo etiquetadas como "IEX, ~2,5 % del
  volumen" junto con las velas SIP consolidadas hasta hace 15 min ("consolidado,
  15 min de retraso").

QUÉ NO DEBES CONSTRUIR
Agentes LLM, analista de noticias generativo, integración con TradingView,
migración a otro framework, paper automatizado sin supervisión, cualquier ruta
live, ni ampliar el universo antes de que B3 sea positivo.
```
