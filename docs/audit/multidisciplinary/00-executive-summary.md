# 00 — Resumen ejecutivo

**Auditoría integral independiente de QIE (Quant Intelligence Engine)**
Repositorio `RobyBaltaretu/QIE-Trading`, rama `main`, commit `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7`. Auditoría del 3 y 4 de diciembre de 2026. Comité de diez expertos independientes más el coordinador.

## Conclusión en una frase

QIE es técnicamente cuidadoso pieza a pieza, pero **no tiene ninguna ventaja estadística demostrada, su replay certifica una estrategia distinta de la que operaría, sus controles de riesgo declarados no están conectados y, con 200 EUR y una acción entera, no puede generar ni la evidencia ni el rendimiento que persigue.** El camino más eficiente no es seguir construyendo paper, sino corregir el replay y la certificación y ejecutar un único experimento preregistrado sobre 2–3 años de datos reales que confirme o descarte la viabilidad.

## Cifras clave

| Indicador | Valor |
|---|---|
| Puntuación ponderada | **33,25 / 100** |
| Madurez técnica / cuantitativa / operativa | 4 / 1 / 1 (sobre 10) |
| Hallazgos | 154: 2 P0, 47 P1, 79 P2 y 26 P3 según el experto; 139 confirmados |
| Problemas consolidados | 18 clústeres: **2 P0** (C01, C02), 16 P1 |
| Suite de tests | 589 passed, **2 failed**; sin CI |
| Cobertura | 100 % del código productivo crítico (C1, C2, C3-operación) revisado línea a línea; 24 tests no leídos línea a línea |
| Fuentes | 96 únicas (53 A, 26 B, 14 C, 3 D); 74 leídas |

## Veredicto por ámbito (madurez, no autorización)

| Ámbito | Veredicto |
|---|---|
| Investigación cuantitativa | **CONDITIONAL GO**: solo offline, tras corregir C01 y la certificación |
| Generación de recomendaciones | **NO-GO** |
| Paper trading supervisado | **NO-GO** |
| Paper trading automatizado | **NO-GO** |
| Preparación para trading real | **NO-GO** (además, prohibido) |
| Existencia de ventaja | **INSUFFICIENT EVIDENCE** |

## Los dos P0

- **C01, horizonte replay ≠ paper** (QIE-AUD-100, 200, 308). El replay cierra cada posición cuando caduca la señal, a los 10–15 minutos. El paper mantendría un bracket `day` hasta el cierre. Para la misma señal, el replay da 0,31R y la posición mantenida 1,63R. En 192 operaciones simuladas no se alcanzó ningún objetivo. Lo detectaron tres expertos de forma independiente y el coordinador lo confirmó en `backtest.py:350-377`.
- **C02, el Risk Gateway nunca se invoca** (QIE-AUD-600). `paper_orchestrator.py:123` escribe a mano `"PASS_RESEARCH"`, y una recomendación sale READY con el kill switch activo y una cotización de hace 20 minutos. Hoy es **latente**, porque el envío no está cableado, pero bloquea toda promoción.

## Acción inmediata para el propietario

1. **Comprobar en Cloudflare Zero Trust si el hostname del túnel que apunta a `127.0.0.1:8765` tiene Cloudflare Access.** Si no lo tiene, el panel de QIE está público y sin autenticación (C07 pasaría a P0). Es lo único de la auditoría que puede estar expuesto ahora mismo, y la configuración no está en el repositorio.
2. **Retirar `.claude-plugin/`** (C06). Publica 11 skills heredadas con las que un LLM puede enviar órdenes por el MCP de Alpaca fuera de todos los controles de QIE. Con `ALPACA_PAPER_TRADE=false` llegarían a real.

## Respuestas a las 18 preguntas fundamentales

1. **¿Estamos construyendo el sistema correcto?** Parcialmente. Investigación primero, determinismo en el riesgo y paper antes que real son decisiones correctas. Pero se ha construido la operativa antes de demostrar que haya algo que operar, y el universo, el capital y el tamaño de una acción son incompatibles con las estrategias elegidas.
2. **¿Lo estamos construyendo correctamente?** Los componentes sí. El sistema no: las uniones no existen y los tests las sustituyen por *fakes* que devuelven `True` (E07, E09).
3. **¿Existe ventaja real o solo una arquitectura que aparenta sofisticación?** Hoy, solo arquitectura. No hay ningún resultado sobre datos reales, y la ventaja no está ni demostrada ni refutada (INSUFFICIENT EVIDENCE).
4. **¿Tenemos datos suficientes y de calidad?** La procedencia es excelente. El contenido no basta: IEX es ≈2,5 % del volumen, no hay fuente de catalizadores ni de universo point-in-time, y no hay ningún dataset real en el repositorio (E05).
5. **¿Las estrategias tienen fundamento financiero?** ORB tiene respaldo académico, pero en la versión *stocks in play* con salida al cierre, no en la implementada. VWAP Pullback necesita datos consolidados. Mean Reversion tiene un R:R de 0,48 (E01, E02).
6. **¿Las reglas, indicadores y umbrales tienen sentido?** Muchos no. El régimen mide volatilidad, hay features homónimas con fórmulas distintas, el alpha 0,0025 no se usa, el stress de costes está duplicado y la estabilidad se supera por construcción (C14, C16; 170 reglas evaluadas).
7. **¿Sabe cuándo operar y cuándo abstenerse?** Se abstiene de más por diseño, lo cual es correcto. Pero lo hace por motivos equivocados: el catalizador es manual y el universo no es operable. Tampoco tiene ventana horaria, límite de reentradas ni cierre por tiempo (E02).
8. **¿Las recomendaciones serían ejecutables?** No. No hay señal en vivo, la propuesta manual caduca en 10–15 minutos y el universo supera el tope de 50 EUR. Solo 3 de 41 rupturas reales eran ejecutables (C12, C13).
9. **¿Es viable la configuración de 200 EUR y coste cero?** Como inversión, no: ≈2 EUR al año incluso con +0,05R. Como laboratorio, solo si la evidencia viene de datos históricos y no de años de paper (E10, C17).
10. **¿Qué impide hoy una operativa fiable?** Los dos P0 y los P1 de la Fase A del roadmap: sin cierre intradía, ledger sin alimentación, límites que se rebasan, autorización nominal, kill switch bloqueado, stream que se cae y ciclo de orden frágil.
11. **¿Qué funcionalidades faltan?** Generador de señales en vivo con el mismo código que el replay, cierre intradía, liquidaciones al ledger, fuente de catalizadores, universo point-in-time, simulador honesto, certificación con potencia, kill switch independiente, autorización real y CI.
12. **¿Qué sobran?** El plugin y las 11 skills heredadas, `trader-broker`, `trader-budget`, `check.py`, `trader-pelosi`, las fuentes Yahoo y Stooq, VWAP Pullback, Mean Reversion y las cadenas hash en seis almacenes. En total, el 44 % del Python productivo es heredado sin uso.
13. **¿Hay sobreingeniería?** Sí en integridad: cadenas hash por todas partes, 9 o más SQLite y revalidación dentro del bucle del replay. Al mismo tiempo falta ingeniería básica: un compositor del flujo, transacciones comunes y una política de riesgo única (E07).
14. **¿Qué sustituir o reconstruir?** La salida y los fills del backtest, la certificación, la autorización y el kill switch. El generador de señales en vivo hay que construirlo desde cero, porque no existe.
15. **¿Qué haría distinto un equipo profesional?** Probar primero la hipótesis offline con un protocolo preregistrado. Usar el mismo código de estrategia en el replay y en vivo (como LEAN, Nautilus o Backtrader). Modelar los costes por operación. Y solo después construir la ejecución.
16. **¿Qué evidencia falta para confiar?** Un experimento offline de 2–3 años sobre datos reales, con el replay corregido, costes de 1 acción, corrección por múltiples hipótesis y criterio de abandono preregistrado. Después, paper solo para validar la ejecución.
17. **¿Riesgo de resultados positivos pero falsos?** Hoy es bajo por la vía estadística: 0 de 2.000 aleatorias certifican. Pero existe por cuatro vías: el fill limit inflado (+0,07–0,11R), la certificación de JSON editables, el holdout reutilizable y el universo elegido con conocimiento actual. Al relajar la certificación, aumentaría.
18. **¿Hoja de ruta más eficiente para demostrar o descartar la viabilidad?** A1 y A7 (hoy), A2, A10, B1 y B2 (semanas), y luego B3, el experimento preregistrado. Con su resultado: seguir hacia paper (Fase C) o abandonar o reformular (`16-improvement-roadmap.md`).

## Índice de entregables

| Archivo | Contenido |
|---|---|
| `01-repository-inventory.md` | Commit, baseline, dependencias, puntos de entrada, inventario con hashes |
| `02-real-architecture.md` | Arquitectura real, diagramas y contraste con ADR-0001 |
| `03` a `12` | Informes de los diez expertos |
| `13-red-team-findings.md` | Las 13 hipótesis adversas y la verificación del coordinador |
| `14-cross-expert-review.md` | Coincidencias, contradicciones y su resolución |
| `15-consolidated-findings.md` | 18 clústeres y la tabla de los 154 hallazgos |
| `16-improvement-roadmap.md` | Fases A–F, 10 acciones y criterios de abandono |
| `17-development-handoff.md` | Cambios, contratos, dependencias, aceptación y regresión por hallazgo |
| `18-final-verdict.md` | Puntuación, veredictos y respuestas explícitas |
| `19-sources-and-evidence.md` | Fuentes A–D y scripts reproducibles |
| `20-coverage-and-test-results.md` | Cobertura por archivo y resultados de pruebas |
| `findings.json`, `audit-state.json` | Datos estructurados y estado de la auditoría |
| `scripts/`, `_work/`, `_shared/` | Scripts reproducibles, fragmentos por experto, brief e inventario |

No se modificó código productivo, ni se enviaron órdenes, ni se usaron credenciales, ni se tocó el holdout oficial.
