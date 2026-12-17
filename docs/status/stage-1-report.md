# Checkpoint 1 · QIE · 17 de diciembre de 2026

**Decisión propuesta: aceptar la fase A para investigación local y pasar a B
sin activar ejecución. Paper y live permanecen bloqueados.** El alcance probado
es el código local y la simulación con transportes de prueba. El operador devuelve
`RESEARCH_ONLY / BLOCKED` por dataset, estrategia, stream, preflight y permiso.
No se ha abierto el holdout oficial ni enviado órdenes. La aprobación de capital
del ADR-0006 no es una autorización operativa.

La suite local completó 581 pruebas y 228 subpruebas. Ver [CI del PR 38](https://github.com/RobyBaltaretu/QIE-Trading/pull/38/checks),
[historial por iniciativa](progress.md) e [informe intermedio](https://github.com/RobyBaltaretu/QIE-Trading/blob/0752854676f6531d9043adb73bdc6812ae1291d1/docs/status/stage-1-report.md).
Las filas históricas de progreso describen el momento de cada PR.

## Evidencia reproducible

La [línea base de la auditoría](progress.md) corresponde al inicio del plan.
Las columnas enlazadas comparan específicamente el árbol 3c058d5 con la revisión
del PR 38, en Windows con Python 3.12 en modo aislado. Se repitieron E04 y E06
sobre un archivo Git del árbol inicial y E09 con salida UTF-8. E07 usa procesos
y directorios temporales. Las cifras de concurrencia pueden variar.

| Ensayo | Al inicio del plan | Antes del bloque | Al terminar |
|---|---|---|---|
| E06 riesgo | T01, T02, T04–T14 y T16 reproducían defectos | [16 REFUTA](evidence/checkpoint-1/before-E06.txt) | [16 REFUTA](evidence/checkpoint-1/final-E06.txt). T03 identifica un llamador, sin demostrar conexión al broker |
| E09 fallos | Fallaban 02, 05–13 y 15 | [FI02 falla](evidence/checkpoint-1/before-E09.txt) | [FI02 falla, FI04 degradado](evidence/checkpoint-1/final-E09.txt). FI05 ampliado. FI08, FI11, FI12 y FI15 pasan |
| E07 integridad | R1 rota 5/5, R2 bloqueado, R3 doble posesión 2/10, R4 huérfana | [R1 rota, R4 BOUND](evidence/checkpoint-1/before-E07.txt) | [R1 íntegra 5/5, R2 código 0, R3 cero dobles en diez, R4 BOUND](evidence/checkpoint-1/final-E07.txt) |
| E04 órdenes | Cancelación terminal prematura | [F16 rotulado erróneamente](evidence/checkpoint-1/before-E04.txt) | [F16 refutado](evidence/checkpoint-1/final-E04.txt). F15 es simulación y F17 acepta subcentavos |

Reproducir cada script desde la raíz con
`python -X utf8 -I docs/audit/multidisciplinary/scripts/<nombre>.py`.
Usar E06_risk_bypass_stress, E09_fault_injection, E07_repro y E04_fault_injection
en serie. El código de salida cero del arnés no significa que todos sus casos pasen.

## Criterios cubiertos y alcance residual

Los identificadores numéricos de la tabla llevan prefijo QIE-AUD-.
Los cierres corresponden al criterio indicado y no certifican operación en mercado.

| Iniciativa | Cierre verificable | Pendiente o límite |
|---|---|---|
| A1 | 604, 705, 800, 905. Retirada la ruta instalable de órdenes del plugin | 801 parcial. Limpieza de lectores heredados en E1 |
| A2 | 100/200, horizonte. Paridad de entrada, objetivo, stop y cierre T−5 en tres trayectorias con OMS simulado | La confirmación de las cancelaciones es instantánea en el ensayo. Fills y costes en B1 |
| A3 | 600. El gateway bloquea la preparación con kill activo y cotización de 20 minutos | Exigir evidencia operativa vigente en C5 |
| A4 | 400, carrera cancelación/fill. 201/402/602 parciales. Corte T−15, cancelación por vencimiento, cierre propio T−5, escalado T−2, límite de dos centavos bajo bid en simulación | Cierre efectivo y reconciliación con broker en C3/C5. Prohibido asumir éxito de una venta limitada |
| A5 | 405/601 parciales. Fills acumulados, liquidación idempotente por ejecución, costes y FX, marca de posición restante a bid | El supervisor simulado usa cachés de prueba. Pendiente alimentación autenticada continua y comprobación con el broker |
| A6 | 603, 606, 607 para bracket, 612 y 615. Riesgo restante, día de Nueva York, cuatro plazas y riesgo retenido hasta asiento verificado | 605 parcial. Costes, gaps y spread empíricos en B1. 608/708 requieren coordinación entre bases |
| A7 | 900/1002 locales. Puerto 48765 en loopback. Host ajeno 421, API sin acceso 401 y autenticada 200, HTML/JS/CSS 200 con hashes de CI | Tarea local Ready, servicio detenido. No se ha comprobado dominio QIE externo ni túnel independiente con Access. Mantener sin publicar |
| A8 | 901, permiso por operación. HMAC v3, nonce fuera del OMS y rechazo de siete sustituciones con el mismo hash. FI05 exige todos los rechazos | 907 parcial. Emisión bloqueada. Dos POST internos de FI05 son de un doble sin red |
| A9 | 702/703, 903/908 en las pruebas de parada y bloqueo. FI08 comprueba borrado y reescritura frente a ancla externa firmada | 610 parcial. Restaurar juntos ledger y ancla antiguos requiere reconciliación externa |
| A10 | 709, recálculo de desarrollo y rechazo del PASS genérico. 701, cadena de evidencias íntegra en 20/20 ensayos de 4 procesos por 50 escrituras | 303 parcial. Falta verificador del protocolo B3. No se admite certificación final por archivo |
| FX | 504/609, edad y bandas comprobadas | La referencia FX no es una cotización de ejecución |

## Pruebas que cambian la interpretación

- PR 34. Compra a 40 y ventas de 0,4 a 39,10 y 0,6 a 39,15. Con FX sintético
  de 1 y costes de 0,05 EUR, el resultado es −0,92 EUR una vez tras dos reinicios.
  Una marca de −0,30 EUR deja de estar disponible al caducar. Sin costes explícitos
  FLAT no completa la sesión. La simulación no modifica el ledger de riesgo paper.
- PR 35. Antes se aceptaban una quinta plaza, una fila alterada, una vinculación
  en el vencimiento y una liberación con solo el intent. Ahora se bloquean las cuatro.
  F16 imprimía DEFECTO fijo aun rechazando la tercera reserva. El control de
  aceptación indebida sigue dando DEFECTO y los errores inesperados se propagan.
- PR 36. [E01 horizonte](evidence/checkpoint-1/E01-horizon.txt) y
  [E01 sintético 60 7](evidence/checkpoint-1/E01-pipeline.txt) dieron salidas
  idénticas antes y después. Los ratios en R ocultaban que a 10 USD se compraban
  seis acciones. La regresión mide directamente la cantidad y ahora exige una.
  Los resultados sintéticos de 240 combinaciones símbolo-sesión no estiman ventaja.
- PR 37. Cambiar símbolo, objetivo, reserva, certificado, origen FX, estrategia o
  caducidad invalidan la firma. Una firma v2 correcta tampoco sirve. FI05 ahora
  utiliza una firma válida antes de cambiar la caducidad.
- PR 38. La lectura antes consultaba dos veces y podía consumir filas distintas
  de las verificadas. Ahora usa una sola instantánea. La escritura verifica la
  cadena dentro del bloqueo. No se ha reparado ni sobrescrito ningún historial real.

## Recuperación y condiciones de continuidad

Ante una diferencia de ancla, asiento o posición, mantener la parada, preservar
copias coherentes de OMS, riesgo, reservas, auditoría y ancla, y contrastar por
execution_id con el extracto independiente del broker. No borrar archivos, generar
un ancla de reemplazo ni liberar una BOUND por antigüedad. Documentar la divergencia,
el saldo, las órdenes pendientes y la aprobación del propietario antes de diseñar
una reanudación. El procedimiento actual no ofrece restablecimiento automático.

**Decisión del propietario pendiente tras el informe.** La fase B debe resolver
simulación, datos SIP e IEX, universo histórico, catalizadores, ORB v2, pruebas
de potencia y protocolo B3. Sin aprobación específica de ese protocolo no se
evalúa el holdout. Un resultado negativo detiene el proyecto para reformulación.
FI02, FI04, R4, F17 y la cadena con datos reales impiden operar. Antes de paper
se exigen también la decisión posterior a B3, cinco sesiones sin envío, aprobación
por operación y presencia del propietario en las primeras veinte sesiones.
