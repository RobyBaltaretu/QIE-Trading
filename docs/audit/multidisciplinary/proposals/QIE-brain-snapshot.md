# QIE — Estado del proyecto y tareas pendientes (snapshot para el brain)

Fecha: 2026-12-04. Fuente: auditoría multidisciplinaria del commit `0c8ad5b` (rama `audit/multidisciplinary-2026-12`), consulta posterior sobre fuentes de datos y confirmaciones del propietario.

## Identidad del proyecto

- QIE (Quant Intelligence Engine), repositorio `RobyBaltaretu/QIE-Trading`. Nació de day-trader-skill.
- Módulos: `qie-research` (datos, features, régimen, estrategias, backtest, certificación), `qie-paper` (Alpaca, OMS, riesgo, panel), `qie-frontend` (terminal React) y `trader-*` (heredados).
- Es independiente de KOGNIT y de Bot Ballenas: no comparte código, credenciales, datos ni infraestructura.
- Restricciones vigentes:
  - Capital: 200 EUR.
  - Coste externo: 0 EUR/mes.
  - Mercado: acciones y ETF de EE. UU. con Alpaca Paper.
  - Operativa: long-only intradía, sin overnight, 1 acción entera.
  - Riesgo: 1/2/3/6/10/20 EUR; exposición 80/25/50 %; 4 posiciones.
  - Trading real prohibido.

## Veredicto de la auditoría

- **Puntuación:** 33,25/100. Madurez técnica 4/10, cuantitativa 1/10, operativa 1/10.
- **Por ámbito:**
  - Investigación: CONDITIONAL GO, solo offline y tras corregir.
  - Recomendaciones: NO-GO.
  - Paper supervisado: NO-GO.
  - Paper automatizado: NO-GO.
  - Preparación para real: NO-GO.
  - Ventaja: INSUFFICIENT EVIDENCE.
- **Hallazgos:** 154 en total, agrupados en 18 clústeres (2 P0 y 16 P1).
- **Diagnóstico:** las piezas están bien construidas, pero no están integradas. No hay ventaja demostrada y no existe la cadena en vivo.

## Problemas críticos (P0)

- **C01:** el replay cierra cada posición cuando caduca la señal (10–15 min), mientras que el paper la mantendría hasta el cierre del día. Se certificaría una estrategia distinta de la que se opera.
- **C02:** el Risk Gateway nunca se llama. `paper_orchestrator.py:123` escribe `"PASS_RESEARCH"` a mano.

## Problemas graves (P1) más relevantes

| Clúster | Problema |
|---|---|
| C03 | Sin cierre intradía: posible overnight sin stop |
| C04 | El control de pérdidas nunca recibe las liquidaciones; los límites 3/6/10/20 EUR no funcionan |
| C05 | Los límites solo frenan después de rebasarse; el riesgo planificado no es la pérdida máxima |
| C06 | El plugin heredado permite a un LLM enviar órdenes por el MCP de Alpaca, con posibilidad de real |
| C08 | La autorización del propietario no autentica a nadie |
| C09 | El kill switch no funciona con el panel abierto |
| C10 | Ciclo de órdenes frágil |
| C11 | El stream muere cuando IEX pasa un minuto sin operaciones |
| C12 | No hay cadena en vivo; las propuestas son JSON manuales |
| C13 | El universo no se puede comprar con 1 acción y 50 EUR |
| C14 | La certificación no tiene potencia y acepta un JSON editable |
| C15 | Simulador optimista y costes irreales |
| C16 | El régimen mide volatilidad, no tendencia |
| C17 | Inviabilidad estadística y económica con las restricciones actuales |
| C18 | La cadena de readiness se rompe con escrituras concurrentes |

## Lo que funciona bien

- Separación paper/live dentro de QIE.
- Procedencia de los datos con hashes.
- Reservas atómicas aunque lleguen peticiones a la vez.
- `client_order_id` determinista.
- La certificación no deja pasar estrategias aleatorias (0 de 2.000).
- El frontend no inventa datos.

## Confirmaciones del propietario

- **2026-12-04:** el túnel de Cloudflare del panel tiene Cloudflare Access. C07 baja a P2 mitigado y A7 pasa a prioridad 2.

## Conclusiones sobre datos (propuesta sujeta a evaluación)

- **Alpaca Basic (gratis):** tiempo real solo de IEX (~2,5 % del volumen, 30 símbolos por websocket). El histórico consolidado (SIP) es gratis desde 2016 si se pide con al menos 15 minutos de retraso.
- **QIE no lo aprovecha:** solo pide IEX con barras de 5 minutos (`alpaca_adapter.py:134`).
- **Adoptar:**
  - SIP histórico de Alpaca.
  - Canales del stream de Alpaca `updatedBars` y `statuses` (halts y LULD).
  - Corporate actions de Alpaca.
  - EDGAR (`acceptanceDateTime`) para catalizadores.
  - Nasdaq Trader como respaldo de halts.
- **Probar:** Finnhub (solo calendario de resultados, hasta medirlo), Tiingo (contraste de IEX), créditos de Databento (validación puntual) y noticias de Benzinga vía Alpaca.
- **Rechazar:** Yahoo, Stooq, Alpha Vantage y el plan gratuito de Massive.
- **Tiempo real consolidado:** no existe gratis. Cuesta 99 USD/mes con Algo Trader Plus, y sería una decisión del propietario.
- **TradingView:**
  - No tiene API de datos y sus términos prohíben la extracción, así que no se integra.
  - Sirve para mirar, porque en tiempo real gratis muestra Cboe (25 % o más del volumen).
  - Permite operar a mano con Alpaca conectado.
  - Esa operativa manual debe ir en una cuenta paper distinta de la de QIE.
- **Cómo opera QIE:**
  - Usa la serie de precios, no las velas dibujadas.
  - La entrada depende de los datos en vivo.
  - El stop y el objetivo de la bracket los ejecuta Alpaca contra el mercado completo.
  - El experimento X1 dirá si IEX basta para decidir.

## Tareas pendientes (en orden)

### Acciones del propietario
- [ ] Retirar `.claude-plugin/` (o aprobar que lo haga el equipo en A1).
- [ ] Abrir una cuenta Alpaca Paper separada para operar a mano desde TradingView.
- [ ] Confirmar en paper que las patas `day` del bracket expiran al cierre (C03).
- [ ] Decidir en cada checkpoint (1–5).
- [ ] Más adelante: decidir si se autoriza Databento (X4) o se paga el tiempo real consolidado.
- [ ] Volver a iniciar sesión en AI_Central_Brain para sincronizar este snapshot.

### Equipo de desarrollo (prompt: `proposals/PROMPT-equipo-desarrollo.md`)
- [ ] **Etapa 0:** suite en verde (reescribir `test_repo.py`) y CI mínima.
- [ ] **Etapa 1 (Fase A):** A1–A10, más FX con antigüedad máxima, 1 acción impuesta, recálculo de riesgo en card e intent, y liberación de reservas con la posición. → **CHECKPOINT 1**
- [ ] **Etapa 2 (Fase B):**
  - B1 simulador y B2 certificación v2.
  - D1 adaptador SIP de 1 minuto y almacenamiento columnar.
  - D2 universo point-in-time y B4 universo operable.
  - B5 catalizadores de EDGAR, B6 régimen y features, B7 estrategias (solo ORB v2).
  - Experimentos X1 y X4.
  - Protocolo de B3 preregistrado. → **CHECKPOINT 2**
- [ ] **Etapa 3:** B3 sobre 2–3 años de SIP. → **CHECKPOINT 3** (si sale negativo, parar y reformular).
- [ ] **Etapa 4 (solo si B3 sale positivo):** C1 señal en vivo con el mismo código que el replay, C2 stream, C3 ciclo de órdenes, C4 transacciones, y experimentos X2 y X5. → **CHECKPOINT 4**
- [ ] **Etapa 5:** C5 conectar el envío y 20 sesiones de paper supervisado. → **CHECKPOINT 5**
- [ ] **Etapa 6 (en paralelo):** E1 limpieza del código heredado, E2 política única, F1–F3 panel, y velas IEX y SIP etiquetadas.

## Qué no construir

Agentes LLM, integración con TradingView, migración a otro framework, paper automatizado sin supervisión, cualquier ruta live, ni ampliar el universo antes de que B3 salga positivo.

## Documentos de referencia (rama `audit/multidisciplinary-2026-12`)

- `docs/audit/multidisciplinary/00-executive-summary.md`
- `16-improvement-roadmap.md`
- `17-development-handoff.md`
- `18-final-verdict.md`
- `22-owner-confirmations.md`
- `findings.json`
- `proposals/21-free-data-sources-proposal.md`
- `proposals/PROMPT-equipo-desarrollo.md`
