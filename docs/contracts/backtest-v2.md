# QIE backtest contract v2: separate entry and holding horizons

Status: research implementation, not strategy certification. Replaces the
timeline semantics of `backtest-v1`; prior replay metrics cannot be reused.

`TradePlan.entry_valid_until` is the latest permissible entry time. It does
not close an already filled position. A candidate entry must begin after
signal latency and before both `entry_valid_until` and `flat_by`; a limit
entry additionally needs a complete bar before the entry cutoff. If no entry
qualifies, the result is `ABSTAIN/NO_ENTRY`.

`TradePlan.flat_by` is mandatory and comes from a verified regular-session
close minus five minutes: 15:55 ET on a full day, 12:55 ET on a 13:00 ET early
close. The replay exits a filled position on the first stop or target event,
or at the opening price of the bar beginning exactly at `flat_by`. It returns
`COMPLETED/FLAT_BY` for that time exit. If bars do not show the deadline at an
exact boundary, the path abstains with `DATA_INCOMPLETE`; it never uses the
closing price of a bar that finishes after the deadline.

The paper OMS already defines the same deadline in `oms.flat_by`. A4 must
bind the verified session close to each order intent and implement durable,
idempotent entry cancellation and position flattening. Until then, replay and
paper execution are **not** equivalent and A2/QIE-AUD-100/200/308 remain
partially resolved. Neither this contract nor synthetic regressions establish
positive expectancy. B1 supersedes the earlier fill and cost assumptions below.

## Ventana de sesion compartida

session_window.from_close deriva el corte de entrada T-15, flat_by T-5 y
escalado T-2 del cierre verificado. Replay y preflight descartan una entrada
que caduque despues del corte. La caducidad no cierra posiciones abiertas.
Los resultados anteriores requieren regeneracion, sin acceder al holdout.

## Paridad de salida

El máximo de cantidad en replay es una acción incluso si el presupuesto de
riesgo y el nocional permiten varias. El pipeline fija precisión entera cero,
de modo que una capacidad inferior a una acción se descarta. La precisión
fraccionaria de los ensayos unitarios genéricos no forma parte del pipeline.

La regresión transmite los niveles del payload bracket al replay. Una entrada
a las 15:01 UTC con caducidad 15:05 puede alcanzar stop u objetivo a las 15:11.
Si no toca niveles, la prueba cancela las dos patas y confirma la venta propia
a T-5, usando un bid compatible con el límite. Comparar precio de salida, hora,
cantidad y PnL bruto. El ejemplo supone latencia nula de cancelación y no mide
la calidad de ejecución de un broker.

## B1. Ejecución y población evaluada

Una barra completa tras la latencia y hasta el vencimiento requiere low <= límite.
Se carga exactamente el límite incluso con apertura mejor. Si abre por encima,
el fin de barra es la cota temporal de entrada. El máximo puede ser anterior
al toque y solo el cierre confirma el objetivo de esa barra. Stop prioritario,
incluido un hueco con apertura inferior al stop. No se infiere orden temporal
en una barra parcialmente observada. No se modela la cola del libro.

Para una acción, cada lado paga el mayor de medio spread de la métrica
disponible al abrir la sesión y 0,005 USD. Hipótesis conservadoras de investigación:
2 pb de deslizamiento por lado, 0,01 USD fijos por orden y 0,03 pb de salida
redondeados hacia arriba al centavo. No son tarifas observadas de Alpaca.
COST_LIMIT descarta antes de simular si coste al stop / (entrada - stop) > 0,15.
El R neto conserva como denominador el riesgo inicial con costes.

Por configuración y sesión-símbolo elegible se guarda una fila de executions.
La prioridad diaria es hora y símbolo. NO_TRADE incluye descartes y candidatos
sin prioridad. NO_FILL suma cero solo a la media por señal admitida. COMPLETED
aporta a ambas medias. execution_metrics reconcilia los tres recuentos, la tasa
de ejecución y ambas medias (null sin denominador). Un cierre desconocido aborta
el lote. Regenerar artefactos anteriores. Nada de esto habilita envíos.

## E3. Paridad de replay

generate valida la integridad del dataset una vez antes de recorrer los símbolos.
La comprobación estructural de sesión descarta su snapshot y no alimenta
la decisión. Cada observación usa solo el prefijo disponible en ese instante.
El benchmark tiene una caché local de 256 claves por ejecución, con fecha,
instante y longitud. Las variantes comparten observaciones de la misma ventana
y conservan su compatibilidad, especificación y primer candidato por separado.
Los filtros previos solo descartan condiciones necesarias de las estrategias v1.
Antes de cambiar esas reglas, comprobar la paridad con generate(reuse=False).
El hash y todas las filas de ejecución deben coincidir.
