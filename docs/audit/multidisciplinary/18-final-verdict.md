# 18 — Veredicto final del comité

Commit auditado: `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7`. Las categorías son evaluaciones de madurez, **no autorizaciones**. El trading real sigue prohibido.

## Puntuación

| Dimensión | Peso | Nota (0–10) | Ponderada | Experto | Cobertura | Criterio dominante |
|---|---|---|---|---|---|---|
| Ventaja cuantitativa y estrategias | 15 % | 2 | 3,0 | E01 (E02 coincide: 2) | ≈85 % | Sin ventaja demostrada; el replay mide otra estrategia (C01); fundamento económico débil |
| Rigor estadístico | 15 % | 3 | 4,5 | E03 | ≈90 % | No es permisiva (0 % de falsos positivos), pero no tiene potencia; el simulador infla los fills limit; el holdout es reutilizable |
| Datos y fuentes de información | 15 % | 4,5 | 6,75 | E05 | ≈90 % | Procedencia y hashes ejemplares; faltan fuentes de catalizadores y universo; IEX ≈2,5 % del volumen |
| Ejecución y microestructura | 10 % | 3 | 3,0 | E04 (E02 coincide: 3) | ≈95 % | Buen diseño defensivo, incompleto y nunca ejecutado de extremo a extremo |
| Gestión de riesgos | 15 % | 3 | 4,5 | E06 | ≈90 % | Gateway no invocado, ledger sin alimentación, sin cierre intradía |
| Arquitectura y calidad de código | 10 % | 4,5 | 4,5 | E07 | estructural 100 % | Componentes buenos, sistema sin integrar, 44 % de código heredado sin uso |
| Inteligencia financiera e IA | 5 % | 3 | 1,5 | E08 | 100 % | No hay IA; la «inteligencia» declarada no existe; la única IA es la ruta peligrosa |
| Seguridad y resiliencia | 5 % | 4 | 2,0 | E09 | ≈90 % | Live inalcanzable desde QIE; autorización nominal; 10 de 15 inyecciones fallan |
| Testing y observabilidad | 5 % | 4 | 2,0 | E09 | ≈90 % | 589 tests, pero con validadores sustituidos por `True`, sin CI y la suite en rojo |
| Viabilidad y experiencia operativa | 5 % | 3 | 1,5 | E10 | ≈90 % | La UX es honesta (≈7); la viabilidad económica y estadística es ≈1–2 |
| **Total** | 100 % | | **33,25 / 100** | | | |

### Valoraciones independientes

| Eje | Nota | Justificación |
|---|---|---|
| Madurez técnica | **4/10** | Hay módulos puros, *fail-closed*, con hashes y tests, pero no existe el flujo que los une. Hay carreras, estados incoherentes y una ruta paralela. |
| Madurez cuantitativa | **1/10** | Cero resultados sobre datos reales. El replay mide una estrategia distinta de la que se operaría y la certificación no tiene potencia. |
| Preparación operativa | **1/10** | No hay generador de señales en vivo ni envío cableado. El stream muere en uso normal. El kill switch no funciona con el panel abierto y los límites de pérdida no reciben datos. |

Hay dos P0 abiertos (C01 y C02) que bloquean cualquier promoción de la investigación y del paper.

## Diagnóstico por ámbito

| Ámbito | Veredicto | Condiciones o motivo |
|---|---|---|
| Investigación cuantitativa | **CONDITIONAL GO** | Continuar **solo** como investigación offline, después de corregir C01 (A2), A10, B1 y B2, y con el experimento preregistrado B3 sobre 2–3 años de datos reales. Ningún resultado producido con el replay actual es válido. |
| Generación de recomendaciones | **NO-GO** | No hay cadena en vivo (C12), el universo es inoperable (C13), el catalizador es manual y no hay ventaja demostrada (INSUFFICIENT EVIDENCE). |
| Paper trading supervisado | **NO-GO** | P0 C02; P1 C03, C04, C05, C08, C09, C10 y C11. El envío no está cableado y no debe cablearse antes de cerrar la Fase A. |
| Paper trading automatizado | **NO-GO** | Todo lo anterior, más C18 y la ausencia de supervisión, alertas y CI. |
| Preparación técnica futura para trading real | **NO-GO** | Prohibido por política. Técnicamente, además, la ruta heredada C06 contradice esa prohibición y no hay ninguna evidencia de ventaja. |
| Existencia de ventaja estadística | **INSUFFICIENT EVIDENCE** | El repositorio no tiene ningún resultado sobre datos reales. El pipeline actual no puede ni demostrar ni refutar una ventaja. |

## Respuestas explícitas

**¿Qué hemos construido bien?**
- La separación paper/live en QIE: hay una allowlist en cinco capas y E09 la ha probado como inviolable.
- La procedencia de los datos: hashes, bytes crudos, reconstrucción determinista y un calendario correcto en DST y medias sesiones.
- Las reservas son atómicas aunque lleguen peticiones a la vez.
- El `client_order_id` es determinista y no se reenvía tras un timeout.
- El OMS solo añade estados y los encadena con hash.
- La certificación no deja pasar estrategias aleatorias.
- El frontend no inventa datos.
- Las dependencias son mínimas y no hay secretos versionados.

**¿Qué hemos construido mal?**
- El horizonte del replay (C01) y el simulador de fills limit (C15).
- La certificación por conjunción de folds, que no tiene potencia (C14).
- La autorización sin autenticación (C08).
- El kill switch bloqueado por el lock (C09).
- El universo sin precio máximo (C13).
- El régimen, que mide volatilidad en lugar de tendencia (C16).

**¿Qué creemos haber construido, pero realmente no funciona?**
- El Risk Gateway: nunca se llama.
- Los límites diario, semanal, de drawdown y el hard stop: no reciben datos.
- El "sin overnight": no hay cierre.
- La "autorización del propietario": no autentica.
- El "análisis cualitativo asíncrono": no existe.
- La "revisión tras 60 sesiones": el contador nunca avanza.
- El "holdout único": es reutilizable.
- La "estabilidad paramétrica": se supera por construcción.
- El "alpha 0,0025": no se aplica.
- El "panel solo local": se publica por cloudflared.

**¿Qué errores son más graves de lo que aparentan?** Están en `15-consolidated-findings.md`, sección «Errores más graves de lo que aparentan»: C01, C04, C08, C09, QIE-AUD-709 y C06.

**¿Qué fuentes de información faltan?**
- Catalizadores: 8-K de EDGAR con `acceptanceDateTime`.
- Halts y LULD.
- SIP histórico (Alpaca con `end` de al menos 15 minutos), para medir RVOL, VWAP y spread.
- `updatedBars`.
- Corporate actions.
- Listados point-in-time con delistados.
- Calendarios macro BLS, BEA y FOMC.

Cada una debe justificarse con una ablation (E05).

**¿Qué fuentes sobran?**
- Yahoo, Stooq y `query*.finance.yahoo.com`: sus términos son incompatibles con este uso y QIE no las necesita.
- House Clerk / `trader-pelosi`: las PTR llegan hasta 45 días tarde y no tienen valor intradía.
- El `facts.py` heredado, que no es point-in-time.

**¿Qué estrategias tienen fundamento?** Solo **ORB sobre *stocks in play***, con respaldo académico (E01: literatura de *opening range* e *intraday momentum*). No en la forma implementada: le falta el filtro de *stocks in play*, la salida al cierre y el stop por ATR. Debe reconstruirse como ORB v2.

**¿Cuáles no tienen evidencia suficiente?**
- VWAP Pullback: BLOCK, porque depende de un VWAP consolidado que IEX no da.
- Mean Reversion: REMOVE, con un R:R de 0,48.
- Las estrategias heredadas: REMOVE.

**¿Qué reglas eliminarías?** El listado completo está en `rules-E0x.json` (170 reglas).
- El veredicto literal `PASS_RESEARCH`.
- `owner_authorized=True`.
- `negative_results_recorded=True`.
- El stress de costes duplicado.
- La exigencia de `fractionable` en el universo.
- La caducidad de la señal como cierre de la posición.
- Los límites heredados de 50/150 USD y 75 %.

**¿Qué reglas modificarías?**
- Los límites de pérdida, para que sean presupuesto restante y no "stop tras rebasar".
- El sizing, para que incluya costes y colchón de gap.
- El fill limit, para que llene al precio límite.
- La certificación, para que use un test agregado con alpha corregido.
- El régimen, para que sea relativo.
- El día de riesgo, que debe ir en hora de Nueva York y no en UTC.
- El tipo FX, con edad máxima y bandas de plausibilidad.

**¿Qué reglas añadirías?**
- Cierre forzado a las 15:50–15:55 ET.
- Cancelación de la entrada al expirar.
- Precio máximo del universo derivado del tope por símbolo.
- Spread relativo máximo.
- Ventana horaria de entrada.
- Límite de reentradas.
- Riesgo mínimo por operación (para que el coste no supere una fracción fija de R).
- Validación del `Host` en el panel.
- Nonce de un solo uso en el permiso.

**¿Qué componentes reconstruirías desde cero?**
- La salida del backtest y su simulador de fills (A2 y B1).
- La capa de certificación (B2).
- La autorización del propietario (A8).
- El kill switch (A9).
- El generador de señales en vivo, que no existe y debe compartir código con el replay (C1).

El resto se corrige en el sitio.

**¿Qué funcionalidades no desarrollarías?**
- Agentes LLM.
- Un analista de noticias generativo.
- IA en riesgo, sizing o ejecución.
- Más vistas de frontend.
- Paper automatizado.
- Migrar a otro framework.
- Ampliar el universo antes de tener ventaja.
- Cualquier ruta live.

**¿Qué impide actualmente confiar en QIE?** No hay ventaja demostrada, el replay no representa lo que se operaría y los controles declarados no están conectados. La causa raíz común es que **los componentes se construyeron y se probaron por separado, pero nunca se integraron**: los tests sustituyen las uniones por *fakes* que devuelven `True`.

**¿Es viable el proyecto con sus restricciones?**
- **Como herramienta económica: no.** Con 200 EUR y una ventaja optimista de +0,05R, rinde ≈2 EUR al año (E10). Más capital solo multiplica el resultado de una ventaja que no está demostrada.
- **Como programa de investigación: posible pero lento.** Con ≤1 operación por sesión, llegar a 300 operaciones exige entre 2,5 y 3,3 años de datos, y solo se detectan ventajas ≥0,11R. La investigación offline sobre datos históricos (B3) evita esperar años de paper.

**¿Qué pruebas pueden demostrarlo?**
- **El experimento preregistrado B3.** Sobre 2–3 años de datos reales, con el replay corregido, el simulador honesto, la certificación con potencia y costes de 1 acción, y un criterio de abandono escrito de antemano. Es la única prueba que responde a la pregunta del proyecto.
- **Los controles negativo y positivo de E03, repetidos tras B2.** Comprueban que la certificación sigue rechazando estrategias aleatorias y que ya acepta ventajas reales.

**¿Qué harías primero si fueras responsable del proyecto?**
1. Retirar hoy el plugin heredado (A1).
2. Comprobar si el panel está expuesto en Cloudflare (A7).
3. Congelar todo el desarrollo de paper y frontend.
4. Dedicar el esfuerzo a A2, A10, B1 y B2, y lanzar B3.
5. Decidir con su resultado.

**¿Qué 10 acciones aportarían mayor valor?** Están en `16-improvement-roadmap.md`, sección «Las 10 acciones de mayor valor».

**¿Qué condiciones justificarían abandonar o reformular el enfoque?** Están en `16-improvement-roadmap.md`, sección «Criterios para abandonar o reformular». En resumen:
- **Abandonar** si B3 no encuentra ventaja neta tras corrección y costes realistas.
- **Reformular** el horizonte, el universo o la política si la ventaja bruta existe pero el coste de una acción o la falta de potencia la hacen inalcanzable.
