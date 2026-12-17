# Etapa 1 · Informe intermedio del 17 de diciembre de 2026

**CHECKPOINT 1 abierto. RESEARCH_ONLY.** No se solicita pasar a la fase B.
La suite local del árbol 421465e suma 543 pruebas y 203 subpruebas correctas.
Los ejercicios adversariales se ejecutan por separado y todavía encuentran defectos.
Sin órdenes, datos de la reserva oficial ni cambios en el servicio desplegado.

## Verificacion posterior del 17 de diciembre

El PR #32 supero 565 pruebas y 221 subpruebas por plataforma y el build de la interfaz.
Se verifico por lectura el ledger local v4, con 500 EUR y cero eventos. Los indicadores
locales de credenciales y FX estaban disponibles. Dataset, stream, certificacion,
preflight y autorizacion seguian bloqueados. No se reinicio el panel.

En el PR #33 se reprodujo un PASS generico con un JSON vacio y hash correcto.
Antes strategy_certified era true. Ahora la escritura falla y las filas previas se
conservan como evidencia no valida. No se evaluo el holdout. La certificacion final
requiere el protocolo B3 aprobado y su verificador. Esta prueba no mide rentabilidad.

## Politica aprobada y ventana compartida

ADR-0006 sustituye la referencia anterior por 500 EUR simulados. Permanecen 1 EUR
por operacion, 2 abiertos, perdidas maxima diaria de 3 y semanal de 6, pausa a 10
y parada a 20. Exposiciones de 125 por simbolo, 250 por sector y 400 brutos.
El tope adicional de 60 USD por accion sigue activo. El replay usa 60 USD como
techo de nocional en moneda de cotizacion. No acredita por si solo sizing en EUR.
Los resultados anteriores no son certificacion de la politica v4.
Replay, preflight y supervisor comparten los plazos del calendario en el PR #31.
Con la nueva politica E06 devuelve 16 REFUTA. FI02 sigue fallando.

## Recuperacion y cierre propio en simulacion

El PR #28 recupera una accion a 39,90 al recibir el acumulado junto con un
ultimo fill de 0,5. Si faltan los acumulados, F06 conserva 0,5 hasta la
reconciliacion REST. El PR #30 exige cantidad de salida explicita, posicion
cero, identificador y limite. El ensayo compra a 40 y cierra a 39,99 con
paridad y cinco centimos de costes. Resultado simulado de -6 centimos una
sola vez tras reiniciar. Un fill tardio de una pata concurrente exige parada.
La contabilidad de sombra no libera reservas paper ni alimenta certificacion.

## Supervisor continuo simulado

El PR #27 comprueba el vencimiento de entrada, reinicio tras una pausa de mas
de cinco segundos, cierre anticipado y falta de confirmacion a dos minutos del cierre.
El bucle registra las acciones y la salud en SQLite sin enviar ordenes. La prueba
de cierre usa un simulador que confirma las cancelaciones y la venta. No acredita
un cierre ejecutado por el broker. Falta integrar observaciones verificadas y
reconciliar el cierre propio antes de declarar completada la etapa.

## Liquidacion parcial de una salida de una accion

El ensayo del PR #26 compra una accion a 40 y vende 0,4 a 39,10 y 0,6 a 39,15.
A paridad EUR/USD, la perdida de 87 centimos mas 5 de costes se registra una sola vez.
La cantidad restante se valora a bid. Se bloquean evidencias incompletas, duplicadas,
fuera de orden o contradictorias. F06 de E04 sigue reproduciendo una entrada con
mensaje parcial perdido. F06b recupera una accion a 40 por REST. No hay envio.

## Repeticion E06 tras verificar reservas

[Salida E06 del PR #25](evidence/2026-12-17/E06-after-615.txt). Los 16 casos devuelven REFUTA.
T12 bloquea el veredicto textual y T15 conserva tres reservas validas de doce. El
libro de referencia no tiene autoridad paper ni sustituye los limites de cartera.
Los resultados anteriores se conservan para comparar.

## Segunda repeticion de E09

[Resultados de los PR #23 y #24](evidence/2026-12-17/E09-after-907.txt).
FI06 y FI08 pasan. El colector firma cinco respuestas y los datos de la recomendacion.
El libro de riesgo detecta truncado y reescritura coherente. FI08 solo prueba corrupcion
binaria del OMS. FI02 falla y FI04 sigue degradado. Las pruebas usan dobles de broker.
El anclaje local no protege contra restaurar simultaneamente datos y evidencia antiguos.

## Actualizacion posterior al corte inicial

[Repeticion E09 tras QIE-AUD-913](evidence/2026-12-17/E09-after-913.txt).
FI13 pasa en Windows con un secreto sintetico cifrado y recuperado por DPAPI.
Se exige PK al cargar y guardar en el almacen. En otros sistemas se exige rechazo sin
persistencia. Los datos no estructurados producen SecretStoreError. Las cadenas Python
siguen sin garantia de borrado en memoria. Siguen fallando FI02, FI06 y FI08.

## Evidencia reproducible

Desde la raíz, ejecutar cada script con Python 3.12 y la opción -I, en un entorno de
prueba sin credenciales de broker. E07 recrea su directorio temporal. La columna inicial
resume la [línea base local](progress.md) del 4 de diciembre. Las salidas actuales están
adjuntas. Los scripts se adaptaron a los contratos nuevos, por lo que las etiquetas
por sí solas no bastan para declarar resuelto un hallazgo.

| Ensayo | Antes | Resultado actual |
|---|---|---|
| [E06_risk_bypass_stress](evidence/2026-12-17/E06_risk_bypass_stress.txt) | T01, T02, T04 a T14 y T16 reproducidos | 15 REFUTA. T12 aún reserva 500 de riesgo y 900000 de caja con un veredicto textual en el módulo heredado |
| [E07_repro](evidence/2026-12-17/E07_repro.json) | R1 rota 5/5, R2 bloqueado, R3 doble posesión 2/10, R4 huérfana | R1 rota 5/5, R2 código 0, R3 doble posesión 0/10, R4 continúa BOUND tras caída, R5 sin autorización |
| [E09_fault_injection](evidence/2026-12-17/E09_fault_injection.txt) | Fallaban 02, 05 a 13 y 15 | Fallan 02, 06, 08 y 13. FI04 bloquea de forma segura pero un 404 interrumpe la recuperación |
| [E04_fault_injection](evidence/2026-12-17/E04_fault_injection.txt) | Cancelación terminal prematura | F12 conserva la acción ejecutada. F15 solo genera un cierre simulado. F17 admite precios fuera del tick |

T03 detecta un llamador en settlement.py, sin demostrar la conexión al broker.
T06 conserva la comparación entre dos SQLite independientes y comprueba la ruta que
usa el operador. No cubre la restauración simultánea de archivos antiguos.
FI13 supone Linux y se ejecutó en Windows. Guardar con DPAPI es normal aquí.
El TypeError con carga escalar y la aceptación del prefijo incorrecto requieren pruebas
independientes. Los POST y DELETE de los ejercicios usan dobles de prueba.

## Qué permite cerrar la evidencia

- QIE-AUD-600, 603, 606 y 703 tienen regresiones específicas. El gateway bloquea la
  parada activa, se aplica presupuesto restante y se recalculan riesgo y exposición.
  La tarjeta y el OMS rechazan incluso un céntimo de discrepancia. R3 complementa
  las pruebas del bloqueo del sistema operativo.
- QIE-AUD-400 queda cubierto para la carrera de cancelación y fill de una acción.
  El resto del ciclo de órdenes tiene escenarios abiertos. El [registro por PR](progress.md)
  separa las correcciones acotadas de los hallazgos parciales.
- El panel local valida Host y credencial, con 16 conexiones y presupuesto de solicitudes.
  La nueva configuración usa 48765 en loopback. Mantener sin publicar hasta verificar
  dominio QIE, túnel independiente y Cloudflare Access. No reutilizar el origen previo.

## Trabajo que impide cerrar la fase

1. A2, A4 y A5. Probar paridad de salidas, supervisión continua, reinicio y cierre propio
   con evidencia de posición. Completar liquidación de parciales, costes, FX y valoración
   en tiempo real sin habilitar transporte de órdenes.
2. A7 a A9. Verificar el aislamiento del panel, proteger la
   cabeza del historial contra reescritura y documentar recuperación. Probar permisos
   vinculados a la operación completa. El marcador de identidad del PR #20 no cubre FI08.
3. A10. Revisar la procedencia de todos los caminos de certificación tras el recálculo
   del PR #16. Repetir pruebas adversariales y separar los defectos diferidos a C3/C4
   (FI02, R1 y R4) de los criterios de fase A. Ninguna estrategia certificada.

Tras el informe definitivo y aprobación escrita vendrán validación de datos, simulación
y protocolo B3. Solo un B3 positivo y la decisión del propietario permiten construir la
cadena en vivo. Después se exigen cinco sesiones sin envío y autorización específica
por operación para las veinte sesiones paper supervisadas.


## Revisión A5 posterior al PR #33

La simulación separa FLAT y SETTLED. En la regresión se compra una acción a 40,
se venden 0,4 a 39,10 y 0,6 a 39,15. Con FX sintético 1 y costes 0,05 EUR, el
resultado es -0,92 EUR una vez tras dos reinicios. La marca al bid 39,50 para
0,6 acciones es -0,30 EUR y deja de estar disponible al caducar. Sin prueba de
costes la sesión termina bloqueada. Esto no demuestra rentabilidad ni fills reales.

Nueva ejecución E06 antes y después con 16 REFUTA. E09 FI08 detecta borrado
y reescritura con ancla independiente. FI02 falla y FI04 degrada recuperación.
E07 R1 y R4 siguen abiertos. R3 arroja cero dobles propietarios en diez ensayos.
E04 F15 solo genera cierre simulado. F16 imprime un veredicto fijo que contradice
la observación de rechazo de la tercera reserva. No usar esa etiqueta como evidencia.

## Revisión A6 de reservas

Antes se aceptaban una quinta plaza de bajo riesgo, una fila alterada a RELEASED,
el vínculo al segundo exacto de vencimiento y la liberación con solo una intención.
Las cuatro sondas se bloquean en el PR #35. El ensayo F16 se ha corregido para
distinguir la aceptación indebida, el rechazo por presupuesto y errores ajenos.
La regresión de liquidación comprueba que CLOSED tampoco libera sin asiento.
La recuperación de huérfanas entre bases sigue en C4.

## Paridad A2

Tres trayectorias sintéticas comparan un replay con el OMS de prueba. A 40 USD
de entrada, las salidas a 39,40, 41,20 y 40 en T-5 coinciden tras vencer la
entrada. La cuarta regresión demuestra un fallo de tamaño independiente. A 10 USD
y 60 USD de techo, antes se compraban seis acciones. Ahora se permite una.
Invalidar resultados anteriores para selección de estrategias. El experimento
sintético E01 no evalúa ventaja estadística ni toca el holdout oficial.

## Revisión A8 del alcance del permiso

El MAC anterior permitía sustituir símbolo, objetivo, reserva, certificado,
origen FX, estrategia o caducidad sin cambiar recommendation_hash. El test
nuevo fallaba en siete de siete mutaciones. Ahora se rechazan todas y un MAC
v2 reconstruido con la clave correcta. FI05 ejercita el cambio de símbolo y
verifica todos sus rechazos. Los dos POST contados por FI05 son de un doble
en memoria para dos casos distintos. No hay peticiones de órdenes al broker.
