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
Use only development inputs. Aggregate bootstrap, multiplicity
correction and a preregistered final evaluator remain B2/B3 work.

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
