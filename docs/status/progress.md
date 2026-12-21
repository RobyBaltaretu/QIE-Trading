# Progreso QIE hacia paper supervisado

Estado: `RESEARCH_ONLY`. Trading real prohibido. Ninguna orden paper autorizada.

## Etapa 2. B4 concentración | feat/B4-symbol-budget

[ADR-0010](../adr/0010-symbol-budget.md) aprobado. 150 EUR por símbolo,
30 % de 500 EUR. Sigue vigente el máximo de 150 USD por acción. Recalcular
selecciones antes de certificar. QIE-AUD-106 y 202 siguen parciales.
E02 I conserva 10 seleccionados y cero sobre el techo sintético.
E10 histórico falla antes y después por cronología incompatible en TradePlan.
Las pruebas de sizing y selección cubren por separado los límites FX y USD.

## Etapa 2. B4 precio máximo | PR #56

[ADR-0009](../adr/0009-price-ceiling.md). Tope adicional 150 USD, sujeto
a 125 EUR por símbolo y al presupuesto restante. E02 I sintético pasa de
8 a 10 seleccionados y cero por encima del techo del escenario. Se conserva
el bloqueo por riesgo y FX. QIE-AUD-106 y 202 parciales. Sin nuevas órdenes.

## Etapa 2. B2 decisión de metodología | PR #55

[ADR-0008](../adr/0008-separate-controls.md), correspondiente a ADR-023 de
Brain, aprobado por escrito. Sigue abierto QIE-AUD-305 hasta prerregistrar
y ejecutar ambos controles y la réplica con barras. Sin cambio de umbrales.

## Etapa 2. B4 spreads IEX | PR #54

QIE-AUD-106, 202 y 507 parciales. Recalcular desde el ledger local en
generación y verificación. El nuevo capturador distingue petición y recepción.
E02 I antes y después 0/8 sobre el tope. [Contrato](../contracts/daily-universe-v1.md).

Dos reconstrucciones idénticas por día. Muestras distintas en orden SPY,
AAPL, MSFT, NVDA, QQQ. Solo investigación, sin sustituir el consolidado.

- 04/12/2026, 5, 187, 210, 463, 1. SHA256
  0ad08a358639fa628511de7f841718a272107605e0c0a49e3e3d034a3f12f2ce
- 18/12/2026, 38, 252, 639, 194, 2. SHA256
  9e8faf9265cdfce8c66e45503a1606a6a7e51c2128ec2652a79b9e563c4e4910

El día 18 QQQ tenía 1478 de 1484 marcas posteriores a la captura. El 20/12
tres GET del reloj paper dieron diferencias positivas frente al PC entre
0,485 y 0,816 segundos incluyendo tiempo de red. W32Time estaba detenido.
No extrapolar la medición al día 18. Pendientes sincronización, validación
en sesión, continuidad corporativa y volumen diario desde datos crudos.
Sin cambios del reloj del equipo ni correcciones retrospectivas.

## Etapa 2. B2 diagnóstico de potencia | PR #53

QIE-AUD-305 sigue bloqueado. [Cálculo y controles](../research/e03-capacity.md).
En el control binario de +0,15R solo 8/100 pasan desarrollo con 766 sesiones.
La barrera de drawdown estresado limita la probabilidad de aceptación a
15,413 % como máximo desde 300 operaciones en ese modelo. A 640 sesiones
la muestra es insuficiente por construcción. Sin cambios de política.

## Etapa 2. B4 selección por sesión | PR #52

QIE-AUD-106 y 202 parciales. [Contrato diario](../contracts/daily-universe-v1.md).
Antes la CLI reutilizaba una métrica por símbolo. Ahora reconstruye la
selección por apertura en generación y verificación. Prueba de dos sesiones
con una ejecución base seguida por exclusión PRICE_MAX en las nueve series.
E02 I permanece en 0 de 8 por encima del tope, pues solo prueba el filtro.
Falta producir las filas diarias desde fuentes crudas, verificar continuidad
corporativa y acumular directorios. Los datos locales de quotes del 18/12/2026
entre 14:30 y 16:52:26 UTC mostraron 533 registros OBSERVED por símbolo.
El menor ask observado fue 134,70 USD, superior al tope vigente de 60 USD.
Es una muestra local, no un mínimo consolidado ni una señal de entrada.

## Etapa 2. B4 ADR-0007 | PR #51

Aprobación escrita 18/12/2026. QIE-AUD-215 y QIE-AUD-1009 corregidos.
Selección sintética regenerada. Antes TEST excluido y ASSET_NOT_ELIGIBLE,
después TEST incluido y preflight válido para una acción con evidencia
sintética. Sin modificación del universo operativo. El preflight v3 exige
cantidad explícita. E02 I permanece en 0 de 8 sobre el tope. E04 mantiene
ocho etiquetas DEFECTO y E09 conserva FI-02 FAIL y FI-14 PASS. Pendiente
la integración con liquidez diaria y replay. Sin órdenes ni holdout.

## Etapa 2. B4 paridad de filtros | PR #50

QIE-AUD-106 y 202 parciales. El selector auxiliar point_in_time aceptaba
60,01 USD y spread cero. Caso sintético HIGH, ZERO, EDGE antes, solo EDGE
después. E02 I sigue en 0 de 8 por encima del tope porque llama a universe.
Este selector auxiliar solo aparece en pruebas. La conexión diaria con
replay y FX sigue pendiente. ADR-0007 estaba entonces en propuesta.

## Etapa 2. D2 observación diaria | PR #49

El 18/12/2026 a las 12:30 UTC el panel local confirmó LISTINGS_CAPTURED
con el mismo hash del directorio fijado a las 07:04 UTC. Se verificó la
relectura automática. Falta observar la captura de un día nuevo.

El panel incorpora un hilo independiente para el directorio, con calendario
verificado, tres intentos espaciados y relectura. Estado en listing-observer.json.
Requiere que esté en marcha la versión nueva del panel antes de la apertura.

## Etapa 2. B4 precio y liquidez | PR #48

QIE-AUD-106 y 202 parciales. E02 caso I actualizado a ADR-0006, antes 22
de 25 por encima de 60 USD, después 0 de 8. El filtro por sesión valida FX
y hora de observación. Pendiente integrarlo con liquidez diaria y replay.
[ADR-0007](../adr/0007-whole-share-eligibility.md) propuesto para 215 y
1009. Requisito de ADR-0003 modificado después por ADR-0007.

## Etapa 2. D2 directorios | PR #47

[Contrato de listados](../contracts/listing-history-v1.md). freeze-listings
conserva los directorios oficiales y cohortes activa e inactiva, una versión
inmutable por día UTC. Captura real verificada 2026-12-18
07:04:41 UTC. 33.551 identificadores, 14.427 activos y 19.124 inactivos.
Digest d99a1c7c20772edd53b43fd4d19f1f0bba0170b2e9deb893bdc025236d81ae01.
Pendientes verificación desatendida, cobertura histórica y conexión B4. No
amplía símbolos operables ni presupone que inactivo equivalga a delistado.

## Etapa 2. D1 particiones de minuto | PR #46

D1 añade --minute-feed a fetch-historical-unverified. Archivos por símbolo y
día UTC con columnas independientes, digest y reconstrucción desde páginas.
Dos símbolos por dos días sintéticos, lectura selectiva y rechazo de alteración.
No se ha medido aún el rendimiento multianual. QIE-AUD-507 sigue abierto.

## Etapa 2. E3 | PR #45

QIE-AUD-712. E07_perf.py . 1 --research-only, 25 símbolos, 1.950 barras.
Antes 43,377 s. Con --reference 62,939 s frente a 1,454 s con reutilización
en la segunda medición, con otras pruebas concurrentes. Mismo run_hash
2a5365c76cc0d51fa093f3e4d4b8c720975ba55d4738221e2f5792c9a0c1a066.
Sin fills en E07. La regresión con fill compara las nueve configuraciones.
La mejora no se extrapola a ORB v2 ni a datos reales.

## Etapa 2. D1 acciones corporativas | PR #44

Captura de evidencia con paginación y relectura. GET real del 2026-12-18
para los cinco símbolos, una página y cero registros observados a las
07:04:57 UTC. Digest 1cfaa5dd9b8eb59752c4b6a8947e27e6e486840994f317996e5e88765766dd8e.
No acredita ausencia de eventos. No se aplica ningún ajuste. QIE-AUD-507
sigue abierto. Falta contrastar disponibilidad histórica y unir por entidad.

## Etapa 2. D1 histórico | PR #43

QIE-AUD-502. E05 incomplete_bar_vs_retrieved_at pasa de FAIL a PASS.
Los datos descargados a las 14:32 no acreditan el cierre de las 14:35.
[Contrato de histórico de minuto](../contracts/alpaca-minute-history-v2.md).
QIE-AUD-507 parcial. Pendientes evidencia de disponibilidad y conexión a ORB v2. La comprobación de FX de
E05 encuentra la excepción de antigüedad y los huecos de stream siguen en C2.

## Etapa 2. X1 | PR #42

[Protocolo previo](../research/x1-protocol.md) y regla de decisión sintética.
QIE-AUD-507 abierto. Sin medición hasta D1, B6 y B7. No autoriza datos en vivo.

## Etapa 2. B2 agregado | PR #41

QIE-AUD-300 y 302 implementados. QIE-AUD-305 bloqueado por potencia, 102
parcial por vecinas. E03_aggregate.py --seeds 100, 640 sesiones sintéticas.
Binaria y mixta sin ventaja: 0/100 intervalos positivos cada una. Con +0,15R:
16/100 y 31/100. En las cuatro celdas, 0/100 pasan desarrollo. Los 325 días
iniciales y los 126 reservados dejan 189 días de test, menos de 300 operaciones
incluso con un fill diario. Con cinco folds completos hacen falta al menos
766 sesiones totales y 300 fills sobre 315 días de test. Es un mínimo teórico,
sin garantía de potencia. No relajar controles. Estos son controles de retornos,
no la réplica de 20 variantes sobre barras del E03 original (NumPy ausente).
Faltan el control de barras, D1/E3, D2, B4-B7, X1 y protocolo B3.

## Etapa 2. B2 registro | PR #40

QIE-AUD-303 (registro) y 300 (índice). E03_registry sintético: antes se
aceptaban 1, 2 y 21. Ahora el alta 2 se rechaza por solapamiento y la 21
por multiplicidad. El operador solo registra desarrollo. B3 sigue cerrado.

## Etapa 2. B1 | PR #39

QIE-AUD-306, 101 y 103. E03 manual: toque NO_ENTRY -> 20, apertura favorable
19,80 -> 20, gap PLAN_INVALID -> STOP 19,30. E01 runaway original queda
en COST_LIMIT, runaway_wide registra NO_FILL. Caso 8,76/0,12 con spread 1 pb:
0,04348 USD (0,3623R). Supuestos de costes pendientes de contraste. El escáner
E01 de fixture usa una fórmula fija y no prueba el pipeline. Pendientes B2,
D1/E3, D2, B4-B7, X1 y protocolo B3. X4 sin autorización. Holdout cerrado.

Base auditada: `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7`.
Auditoría fusionada a `main`: `0073aefabb30a09a0d4f44a655576b3de8b42e5e`.

| Etapa | Iniciativa | Estado | PR | IDs / criterio | Bloqueo |
|---|---|---|---|---|---|
| 1 | Integridad del registro de evidencias | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/38/checks) | [PR #38](https://github.com/RobyBaltaretu/QIE-Trading/pull/38) | QIE-AUD-701. 20/20 con cuatro procesos, 200 escrituras por ensayo | QIE-AUD-708 entre bases sigue abierto |
| 1 | A8 HMAC de la operación completa | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/37/checks) | [PR #37](https://github.com/RobyBaltaretu/QIE-Trading/pull/37) | QIE-AUD-901/907. Siete sustituciones rechazadas, antiguo MAC inválido, FI05 reforzado | Emisión bloqueada por política y C5 |
| 1 | A2 paridad de salidas | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/36/checks) | [PR #36](https://github.com/RobyBaltaretu/QIE-Trading/pull/36) | QIE-AUD-100/200/612. Stop, objetivo y cierre sintéticos con una acción | Las hipótesis de fills y costes siguen pendientes de B1 |
| 1 | A6 reservas hasta liquidación | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/35/checks) | [PR #35](https://github.com/RobyBaltaretu/QIE-Trading/pull/35) | QIE-AUD-607 vida de la reserva bracket. F16 corregido, cuatro posiciones y verificación del asiento | C4 pendiente para huérfanas y coordinación entre bases |
| 1 | A5 contabilidad del supervisor simulado | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/34/checks) | [PR #34](https://github.com/RobyBaltaretu/QIE-Trading/pull/34) | QIE-AUD-405/402 parciales. Marca en EUR, liquidación de parciales y cierre propio tras reinicio | Falta la cadena de datos operativa y paridad completa |
| 0 | E1a: contrato del repositorio QIE y limpieza de dashboard | Fusionado | [PR #1](https://github.com/RobyBaltaretu/QIE-Trading/pull/1) | QIE-AUD-911; 608 tests y 95 subtests verdes | — |
| 0 | E4: CI pytest y build reproducible del frontend | Fusionado | [PR #2](https://github.com/RobyBaltaretu/QIE-Trading/pull/2) | QIE-AUD-911, QIE-AUD-912 (CI/build); tres jobs verdes | — |
| 1 | A1: retirar ruta heredada de órdenes | Fusionado | [PR #3](https://github.com/RobyBaltaretu/QIE-Trading/pull/3) | QIE-AUD-604, 705, 800, 905; 801 parcial | Gate operativo A2–A9 sigue pendiente |
| 1 | Restaurar política escrita de EUR 200 | Fusionado | [PR #4](https://github.com/RobyBaltaretu/QIE-Trading/pull/4) | ADR-0003/0004; schema v3, migración solo ledger vacío; CI verde | A2–A10 y aprobación específica para cada orden |
| 1 | A2: separar ventana de entrada y salida del replay | Fusionado | [PR #5](https://github.com/RobyBaltaretu/QIE-Trading/pull/5) | QIE-AUD-100/200/308, resolución parcial; 511 tests y 186 subtests | A4 debe vincular `flat_by` al OMS y ejecutar el cierre |
| 1 | A3: Risk Gateway obligatorio en preparación | Fusionado | [PR #6](https://github.com/RobyBaltaretu/QIE-Trading/pull/6) | QIE-AUD-600; E06 T01 queda REFUTA; 511 tests y 186 subtests | Sin estados de halt autenticados el dry-run operativo bloquea |
| 1 | A6: presupuesto prospectivo y día de riesgo NY | Fusionado | [PR #7](https://github.com/RobyBaltaretu/QIE-Trading/pull/7) | QIE-AUD-603; E06 T02/T16 REFUTA; QIE-AUD-605 parcial | Costes/spread/gaps reales requieren B1; settlement OMS requiere A5 |
| 1 | FX: antigüedad, banda y gate visible | Fusionado | [PR #8](https://github.com/RobyBaltaretu/QIE-Trading/pull/8) | QIE-AUD-504/609; E06 T07 REFUTA; CI verde | ADR-018 pendiente, FX BCE no transaccional |
| 1 | Reservas BOUND: riesgo vivo tras caducar la entrada | Fusionado | [PR #9](https://github.com/RobyBaltaretu/QIE-Trading/pull/9) | QIE-AUD-406/607/909 parcial; E06 T04 corregido: CONFIRMA → REFUTA; CI verde | A5/C4: settlement, reconciliación y unidad transaccional |
| 1 | A9: kill switch independiente y lock del SO | Fusionado | [PR #10](https://github.com/RobyBaltaretu/QIE-Trading/pull/10) | QIE-AUD-702/703/903/908; E07 R2 CLI=0, R3 0/10; E09 FI-09/10/11 PASS; CI verde | Raíz de runtime alternativa y anclaje/HMAC de ledger siguen pendientes |
| 1 | A7: Host allowlist y autenticación local del panel | Fusionado, local | [PR #11](https://github.com/RobyBaltaretu/QIE-Trading/pull/11) | QIE-AUD-900/1002 parcial; E09 FI-12 FAIL → PASS | Hostname QIE propio y Access externo por verificar; puerto propio 48765, 16 hilos y 30 GET/s |
| 1 | A8: HMAC por orden y nonce durable | Fusionado | [PR #12](https://github.com/RobyBaltaretu/QIE-Trading/pull/12) | QIE-AUD-901 parcial; E09 FI-05 FAIL → PASS, 528 tests/196 subtests | Ver revisión posterior de T10. C5 pendiente |
| 0 | E1a reloj HTTP 429 | Fusionado | [PR #13](https://github.com/RobyBaltaretu/QIE-Trading/pull/13) | 6 pruebas Network offline | Sin cambio operativo |
| 1 | A4 cancelación y cierre intradía | Simulación fusionada | [PR #14](https://github.com/RobyBaltaretu/QIE-Trading/pull/14) | QIE-AUD-400 F12 recupera FILLED y dos patas. 201/402/602 parciales | Supervisor continuo, evidencia real y permiso de cierre pendientes |
| 1 | A5 liquidación de bracket | Parcial fusionado | [PR #15](https://github.com/RobyBaltaretu/QIE-Trading/pull/15) | QIE-AUD-601/405/607, T03 REFUTA, pérdida sintética 92 céntimos | Alimentación de costes/posición/FX real, fills parciales y cierres propios |
| 1 | A10 regeneración de resultados | [CI](https://github.com/RobyBaltaretu/QIE-Trading/actions/runs/50131475225) | [PR #16](https://github.com/RobyBaltaretu/QIE-Trading/pull/16) | QIE-AUD-709, 303 parcial | B2 registro global por periodo y B3 aprobado pendientes |
| 1 | Entrada LONG, TTL máximo 10 s y una acción | Fusionado | [PR #17](https://github.com/RobyBaltaretu/QIE-Trading/pull/17) | QIE-AUD-612/615 parciales, E06 T08/T11 REFUTA | T12 y centralización pendientes |
| 1 | A8 separación de preview | Fusionado | [PR #18](https://github.com/RobyBaltaretu/QIE-Trading/pull/18) | QIE-AUD-901/704 parciales, E06 T10 REFUTA y FI05 PASS | C5 y reconciliación de reserva huérfana R4 pendientes |
| 1 | Riesgo y nocional en tarjeta y OMS | Fusionado | [PR #19](https://github.com/RobyBaltaretu/QIE-Trading/pull/19) | QIE-AUD-606, E06 T09 CONFIRMA a REFUTA | T12 pendiente |
| 1 | A9 ruta fija y marcador OMS/riesgo | Fusionado | [PR #20](https://github.com/RobyBaltaretu/QIE-Trading/pull/20) | QIE-AUD-610 parcial, E06 T06 REFUTA en CLI, E07 R2 exit 0 y R3 0/10, FI11 PASS | Falta anclar la cabeza fuera de ambas bases y definir la reanudacion firmada |
| 1 | Almacenamiento DPAPI y validacion de ID paper | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/22/checks) | [PR #22](https://github.com/RobyBaltaretu/QIE-Trading/pull/22) | QIE-AUD-913 parcial, FI13 FAIL a PASS | No garantiza borrado de cadenas en memoria |
| 1 | Preflight firmado | Fusionado | [PR #23](https://github.com/RobyBaltaretu/QIE-Trading/pull/23) | QIE-AUD-907 parcial, FI06 FAIL a PASS | FI08 y transporte supervisado pendientes |
| 1 | Cabeza firmada de riesgo | Fusionado | [PR #24](https://github.com/RobyBaltaretu/QIE-Trading/pull/24) | QIE-AUD-907/610 parciales. FI08 FAIL a PASS | Restauracion simultanea, OMS y reservas pendientes |
| 1 | Reservas de investigacion v2 | Fusionado | [PR #25](https://github.com/RobyBaltaretu/QIE-Trading/pull/25) | QIE-AUD-615, T12 BLOCK, T15 tres reservas de doce | Solo investigacion, sin autorizacion paper |
| 1 | A5 salida en varias ejecuciones | Fusionado | [PR #26](https://github.com/RobyBaltaretu/QIE-Trading/pull/26) | QIE-AUD-405/601 parciales. 0,4 + 0,6 y perdida de 92 centimos una vez | F06 entrada incompleta, cierres propios y evidencia real pendientes |
| 1 | A4 supervisor continuo simulado | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/27/checks) | [PR #27](https://github.com/RobyBaltaretu/QIE-Trading/pull/27) | QIE-AUD-402/602 parciales. Corte de entrada T-15, cierre T-5 y bloqueo T-2 | Sin transporte ni servicio desplegado |
| 1 | A5 acumulados de entrada | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/28/checks) | [PR #28](https://github.com/RobyBaltaretu/QIE-Trading/pull/28) | QIE-AUD-405 parcial, F06-rest y F06-ws OK | Sin acumulados se requiere REST |
| 1 | A5 cierre propio simulado | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/30/checks) | [PR #30](https://github.com/RobyBaltaretu/QIE-Trading/pull/30) | QIE-AUD-402/405/601 parciales. Una liquidacion tras reinicio, parada por salida concurrente | Falta evidencia del broker |
| 1 | A2 ventana de sesion compartida | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/31/checks) | [PR #31](https://github.com/RobyBaltaretu/QIE-Trading/pull/31) | QIE-AUD-100/200/308 parciales. Replay y preflight excluyen caducidad posterior a T-15 | Paridad de fills pendiente |
| 1 | ADR-0006 aprobado, capital paper 500 EUR | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/32/checks) | [PR #32](https://github.com/RobyBaltaretu/QIE-Trading/pull/32) | Politica v4, limites 125/250/400 EUR y 60 USD por accion. Perdidas 3 y 6 EUR | Sin envio ni certificacion |
| 1 | A10 rechazo de PASS sin experimento final | [CI](https://github.com/RobyBaltaretu/QIE-Trading/pull/33/checks) | [PR #33](https://github.com/RobyBaltaretu/QIE-Trading/pull/33) | QIE-AUD-709/303 parciales. Un JSON vacio ya no certifica por etiqueta | B3 requiere aprobacion y un verificador independiente |
| 1 | CHECKPOINT 1 | Continuación autorizada | [Informe](stage-1-report.md) | Alcance de investigación local y simulación. No autoriza operativa | Riesgos residuales en C3/C4 |
| 2 | B1–B7, D1–D2, X1, X4 | En curso | #39, #40, #41 | CHECKPOINT 2 y protocolo B3 | Potencia insuficiente. X4 sin autorización |
| 3 | B3 | Bloqueado | — | Experimento preregistrado, holdout una sola vez | Aprobación escrita de CHECKPOINT 2 |
| 4 | C1–C4, X2, X5 | Bloqueado | — | Cadena en vivo y CHECKPOINT 4 | B3 positivo y decisión del propietario |
| 5 | C5 | Bloqueado | — | Paper supervisado y CHECKPOINT 5 | CHECKPOINT 4 y permiso por orden |
| 6 | E1–E2, F1–F3 | Pendiente | — | Simplificación y veracidad del producto | F3 requiere ADR aprobado |

## Línea base local (2026-12-04)

- `py -3.12 -m pytest -q -p no:cacheprovider tests audit-tests`: 614 passed, 1 failed, 85 subtests passed. Falló una aserción temporal del stream; su ejecución aislada pasó (14 tests verdes junto con `test_repo.py`).
- E06: T01 confirma el bypass del gateway; T02, T04–T14 y T16 confirman otros fallos. T03 devuelve `REFUTA` porque el propio script aparece entre los supuestos llamadores productivos de `record_settlement`; no demuestra integración real. T15 refuta correctamente el exceso concurrente del almacén SQLite heredado.
- E09: FI-02, 05–13 y 15 fallan; FI-01, 03 y 14 pasan; FI-04 está bloqueado de forma segura pero la recuperación se degrada.
- E07: R1 cadena rota en 5/5 ensayos, R2 kill switch bloqueado por lock, R3 dos poseedores en 2/10 ensayos, R4 reserva huérfana. R5 informa `owner_authorized=false`, a diferencia del hallazgo auditado en el commit anterior.
- La propuesta de 1.000 EUR (ADR-0005 local / ADR-012 en Central Brain) no recibió aprobación formal y queda retirada por la restricción escrita posterior. La política operativa se restaura a 200 EUR y 1 EUR en una rama separada, aún sin activar ejecución. El ledger v2 de 1.000 EUR solo se migrará si todas las tablas de actividad paper están vacías.

Los scripts E06/E09/E07 son pruebas aisladas sin red y sin credenciales. Sus etiquetas `CONFIRMA` o `FAIL` describen el script, no sustituyen una prueba de integración ni autorizan operaciones.

## A1: retirada de la ruta heredada

- Antes: E08 `7/7` debilidades presentes; E06 T13 permitía `PASS` para una cuenta LIVE y T14 aceptaba precios sin marca temporal. El plugin raíz y `trader-broker` exponían `place_stock_order`.
- Después: E08 `6/7` debilidades presentes; B1 pasa porque `trader-broker` ya no existe en el árbol activo. N1–N5 y P1 continúan fallando en código legado de lectura; QIE-AUD-801 queda **parcial** hasta E1. E06 T13/T14 pasan de `CONFIRMA` a `REFUTA` por retirada de `check.py` activo. T03 pasa a `CONFIRMA` tras corregir una exclusión de rutas que solo funcionaba en Unix; sigue sin existir llamador productivo de `record_settlement`.
- `oms.flat_by` porta el plazo de cinco minutos antes del cierre verificado (15:55 ET en sesión regular; 12:55 ET en media sesión), y `build_intent`/`validate_intent` exigen recompensa/riesgo ≥1. El **scheduler de cancelación y aplanado aún no existe**: A4 sigue bloqueando paper.
- El archivo histórico está en `docs/audit/multidisciplinary/archive/`, con manifiestos y skills renombrados. Su código no se importa en QIE ni se distribuye como plugin.
