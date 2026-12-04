# 14 — Revisión cruzada del comité

## Método

Los diez expertos trabajaron sin leer los informes de los demás. El coordinador agrupó sus 154 hallazgos en 18 problemas consolidados (clústeres C01–C18 en `findings.json`). Para cada clúster se comprobó:

1. Si lo detectaron varios expertos de forma independiente.
2. Si había discrepancias de severidad o de diagnóstico.
3. Si el coordinador lo reproducía o confirmaba leyendo el código (ver la sección final de `13-red-team-findings.md`).

Todos los P0 y P1 consolidados tienen al menos dos revisores. La excepción es C18: lo revisó un solo experto, aunque lo reprodujo 5 de 5 veces.

## Coincidencias (detección independiente)

| Clúster | Detectado por | Lectura |
|---|---|---|
| C01 Horizonte replay ≠ paper | E01, E02, E03 (+ coordinador) | Tres perfiles distintos llegaron al mismo defecto por caminos diferentes: matemático, operativo y estadístico. |
| C02 Gateway no invocado | E06, E07 (+ coordinador) | E04 y E09 también constatan que el envío no está cableado. |
| C03 Sin cierre intradía | E02, E04, E06; E01 recomienda rescatar `flat_by 15:55` | El código heredado sí tenía el cierre a las 15:55 (`trader-alerts/alerts.example.json`). QIE lo perdió. |
| C06 Ruta LLM→broker | E02, E06, E07, E08, E09 | Es la coincidencia más amplia del comité. |
| C07 Panel por cloudflared | E09, E10 (+ coordinador) | Ambos lo dejan como probable por falta de la configuración del túnel. |
| C12 Sin cadena en vivo / JSON manuales | E01, E02, E05, E07, E08 | — |
| C13 Universo inoperable | E01, E02, E06, E07, E10 | Precio máximo estimado entre 50 y 60 USD por todos. |
| C17 Inviabilidad estadística | E01, E03, E06, E10 | Las estimaciones independientes de tiempo para llegar a 300 operaciones (1,2–4,8 años, 1,5–3 años, 2,5–3,3 años) se solapan. |
| PDT | E02, E10 | Ambos citan FINRA RN 26-10, que sustituye el mínimo de 25.000 USD con vigor desde el 2026-06-04. |

## Contradicciones y cómo se resolvieron

| Tema | Posiciones | Resolución del comité | Prueba que lo zanjaría |
|---|---|---|---|
| Severidad de C01 | E01 P0; E02 y E03 P1 | **P0.** Por la definición del encargo («invalidez fundamental de resultados»), ninguna certificación producida con este replay sirve para promover a paper. | Ninguna: el defecto se lee directamente en el código y está reproducido (0,31R frente a 1,63R para la misma señal). |
| Severidad de C02 | E06 P0; E04 y E09 sin P0 porque hoy no hay envío | **P0 latente.** Es un control declarado obligatorio y *fail-closed* que el código salta con un literal. Bloquea la promoción del componente afectado aunque hoy no sea explotable. | Cablear el gateway y probar que el caso T01 de E06 (kill switch activo y cotización de 20 minutos) queda bloqueado. |
| Severidad de C06 | Varios P1; argumento para P0 | **P1 con bloqueo inmediato.** Hace falta configuración deliberada (claves live y `ALPACA_PAPER_TRADE=false`) y la aprobación "Allow once". **Desacuerdo legítimo documentado:** quien considere que la mera existencia de una vía live contradice la prohibición expresa puede tratarlo como P0. La corrección es la misma en ambos casos y va primera. | Retirar `.claude-plugin` y comprobar que ningún `SKILL.md` instalable referencia `place_stock_order`. |
| Severidad de C07 | E09 «P0 si no hay Access»; E10 P1 | **P1 probable, condicionado.** Escala a P0 si el hostname público no tiene Cloudflare Access. | **Acción del propietario:** revisar en Cloudflare Zero Trust si el hostname del túnel tiene una aplicación Access, y hacer `curl` anónimo a `/api/status` desde fuera. |
| Cuota de IEX | E05 ≈2,5 % (dato de Alpaca, nivel A); E04 3–5 % (prensa, nivel C) | Se adopta **≈2,5 %**, la cifra de nivel A. La conclusión es la misma con cualquiera de las dos cifras. | — |
| Escala de IA | E08 3/10 aunque «determinista es correcto» | Se mantiene. La nota no penaliza la ausencia de IA en el camino crítico. Penaliza que la "inteligencia" declarada (análisis cualitativo, catalizadores) no exista y que la única IA del repositorio sea la ruta peligrosa C06. | — |
| ¿Certificación permisiva o restrictiva? | E01 (estabilidad vacía, P1) frente a E03 (0 % de falsos positivos) | **Compatibles.** La estabilidad paramétrica es un gate vacío, pero los demás gates, combinados por conjunción entre folds, rechazan casi todo. El sistema no deja pasar ruido, pero tampoco detecta señal. | Control positivo después de rediseñar (ver el handoff de C14). |
| ¿Stops estrechos? | Hipótesis del encargo; E02 lo mide | **Refutada.** Los stops miden entre 1,2 y 2,2 veces el ATR de 5 minutos. El problema es el coste en R. | — |

## Hallazgos exclusivos de un experto que el comité respalda

- **QIE-AUD-701** (E07): carrera en la cadena de readiness. Reproducido 5 de 5.
- **QIE-AUD-709** (E07): la certificación acepta `net_r` leídos de un JSON editable. El coordinador lo considera tan grave como C14 y lo incluye en ese clúster.
- **QIE-AUD-500** (E05): un minuto IEX sin operaciones mata el stream. E04 coincide en que el stream es frágil (QIE-AUD-401).
- **QIE-AUD-306** (E03): el fill limit al precio de apertura. Es el único sesgo medido que fabrica ventaja.
- **QIE-AUD-801** (E08): inyección de prompt indirecta. Solo afecta a la ruta heredada.

## Falsos positivos y hallazgos refutados

- El acceso live desde `qie-paper` queda refutado (E09, FI-01).
- No hay *look-ahead* en features ni en señales (E01, E03).
- No hay secretos versionados, ni uso de `eval`, `pickle` o `shell=True` (E09).
- Que el frontend muestre datos falsos queda refutado: no hay mocks ni PnL inventado (E10). Las métricas que engañan son valores por defecto y contadores nunca alimentados.
- QIE-AUD-312 (E03) queda como **hipótesis**, no como defecto.

## Riesgos multidisciplinares y consecuencias no previstas de las soluciones

1. **Cablear el envío (QIE-AUD-404) antes de cerrar C02–C05 y C08–C10 convertiría riesgos latentes en reales.** El orden del roadmap es obligatorio: primero los controles, después la ruta.
2. **Corregir C01 alargando la salida hasta el cierre cambia toda la economía de las estrategias.** Los resultados previos dejan de ser comparables, porque la varianza por operación sube. El tamaño muestral necesario (C17) debe recalcularse con la nueva distribución.
3. **Relajar la conjunción de folds (C14) sin corrección por comparaciones múltiples abriría la puerta al *data snooping*.** El rediseño debe hacerse junto con el registro de todas las variantes probadas y el *deflated Sharpe* o el PBO.
4. **Añadir universo barato para cumplir con 1 acción aumenta spread, ticks relativos y riesgo de halts (C13 frente a C15).** Las acciones de 5–15 USD son justo donde el coste en R es peor. Un universo operable con 200 EUR puede ser incompatible con una ventaja neta positiva.
5. **Subir el capital resuelve la granularidad (C13) pero no la ventaja (C17).** Un nocional ficticio en paper resuelve la granularidad sin arriesgar nada (E10).
6. **Eliminar los módulos heredados quita también el cierre `flat_by 15:55` y el riesgo mínimo.** Hay que portarlos a QIE antes de borrarlos (E01, E07).

## Discrepancias metodológicas

- E03 sustituyó el backtest por una réplica rápida para el control negativo. La cotejó con `simulate_trade` en 1.500 operaciones, sin ninguna discrepancia. El primer lanzamiento de 300 semillas se perdió al reiniciarse el entorno, y las cifras publicadas corresponden a 100 semillas (2.000 experimentos).
- E06 y E07 no pudieron leer fuentes web. Sus hallazgos no dependen de fuentes externas. Las comparaciones de E07 con LEAN, NautilusTrader y Backtrader son de nivel C y no se verificaron.
- E03 identificó 8 fuentes de nivel B (DSR, PBO, Reality Check, SPA…) sin poder leerlas por el límite de uso. Constan como no leídas en `19-sources-and-evidence.md`.
- Varios subagentes no pudieron escribir su `summary-EXX.md`. El coordinador los transcribió a partir de sus informes finales, sin alterar las conclusiones.
