# Certification gates v2 — Stage A

Development only. The operator requires a v2 batch plus the original bundle,
calendar, universe, catalyst evidence and benchmark. Generation records the
source hash and verifies it again after replay. Evaluation replays the bundle
using the current code, compares the complete canonical digest, and consumes
only in-memory series from that replay. A changed input, neighbor, return or
source tree invalidates the batch. The registered calendar and dataset hashes
are mandatory. Input authenticity beyond these checks remains a data gate.

The experiment registry stores all fold hashes, missing folds and development
metrics before assessing the gate. The evidence flag requires registry readback
and the result digest participates in finalization. A positive development
sample remains insufficient. The operator cannot consume the official holdout.
Use only development inputs. The final evaluator remains blocked pending B3 approval.

## Informe de desarrollo y autorizacion

En etapa A el evaluador solo publica REJECT o INSUFFICIENT_EVIDENCE. La API
generica de readiness no puede emitir una certificacion a partir de un hash de
archivo y una etiqueta PASS. Las filas antiguas conservan su historial con
valid=false. Un futuro lector de B3 debera verificar la identidad del protocolo
aprobado, periodo unico, codigo, datos y resultados recalculados. Restaurar PASS
en la lista de estados no implementa esa verificacion.

## Integridad de los registros de investigación

Cada alta adquiere BEGIN IMMEDIATE antes de verificar la cadena y derivar la
cabeza. Una transacción ajena, una cadena dañada o la imposibilidad de adquirir
el bloqueo impiden añadir evidencia. latest consume las mismas filas que verificó.
No se reconstruye un historial roto automáticamente. El coste de verificación
es lineal en el número de eventos por alta. Este registro es de evidencias
de baja frecuencia y no debe recibir ticks de mercado.

## B2. Exclusión temporal en el registro

Los experimentos de desarrollo no reservan fechas ni pueden registrar una
evaluación final. Un alta final debe incluir holdout_start y holdout_end
(ISO YYYY-MM-DD, ambos inclusivos). El registro SQLite consume el intervalo
al registrar, antes de calcular resultados. BEGIN IMMEDIATE serializa la
comprobación y el alta. Un solapamiento de un día basta para rechazarla,
incluso tras un fallo o rechazo, con otra estrategia o con otro dataset.
Una evaluación antigua sin fechas verificables impide nuevas reservas.
Hipótesis válidas de 1 a 20. No se admiten folds posteriores a la evaluación.

La garantía se limita a un único registro persistente. El futuro ejecutor B3
debe fijar su ubicación y vincular las fechas al protocolo aprobado y al
dataset verificado antes de leer datos. El operador de desarrollo sigue sin
ruta de evaluación final. Los ensayos emplean exclusivamente fechas ficticias.

## B2. Desarrollo agregado

El operador evalúa únicamente la unión cronológica disjunta de los tramos
test. Cada fold aporta hash, n, media, PF y drawdown descriptivos. El único
FoldEvidence que decide en desarrollo es aggregate-oos. Un intervalo positivo
no autoriza una operación. La evaluación final sigue inaccesible por el CLI.

Se remuestrean 5.000 veces bloques circulares de cinco sesiones con semilla 19.
En cada réplica se divide la suma de R netos por el número de operaciones.
Se conservan los días vacíos en el calendario y se bloquea una réplica sin
operaciones. Bonferroni conservador para 20 hipótesis, incluidas las vecinas,
alpha unilateral 0,05/20 = 0,0025. No se reciclan huecos por cambiar de estrategia.
La cota inferior es el cuantil 0,0025. Se informan también el cuantil 0,9975,
la semilla, los hashes y el recuento por variante. Vecinas con trayectoria
idéntica no acreditan estabilidad. La familia abarca el registro persistente.
Los registros previos sin desglose de variantes requieren revisión antes de B3.

Estrés separado con costes realizados simulados multiplicados por 1,5 y
riesgo inicial fijo. Se exige media positiva, PF >= 1,3 y drawdown <= 10R
también bajo estrés. Se conservan 300 operaciones mínimas y los otros filtros.
La réplica sintética E03_aggregate usa 0,04R de coste base declarado. El replay
usa el coste específico de cada fill dividido por su riesgo inicial con costes.

## Control de capacidad de desarrollo

[ADR-0008](../adr/0008-separate-controls.md) separa la potencia del
contraste y la admisión financiera en pruebas sintéticas. La estrategia
sigue sujeta a todos los controles. Publicar ambas frecuencias por separado.


El [diagnóstico E03](../research/e03-capacity.md) usa el plan real y una
cota de supervivencia al drawdown para el control binario sintético. No
sustituye el ensayo sobre barras, no reduce umbrales y no habilita B3.
