# ADR-0007 | Elegibilidad con una acción entera

Aprobado por escrito por el propietario el 18 de diciembre de 2026.
Respuesta «Si, apruebo» a la propuesta explícita ADR-0007. Corresponde
a la propuesta ADR-022 de Central Brain. Modifica únicamente la exigencia
de fraccionabilidad del ADR-0003.

QIE evalúa una sola acción entera según ADR-0004 y ADR-0006. Un activo
activo y negociable con fractionable=false puede superar este filtro.
El indicador booleano del broker sigue siendo obligatorio en la selección
y el preflight. Una cantidad distinta de uno bloquea incluso si el activo
es fraccionable. Cualquier otro modo requiere una nueva decisión.

Regenerar la selección con la política actual. El hash de política cambia.
Los informes firmados v2 no son válidos en el preflight v3, que vincula la
cantidad a la recomendación. Ante discrepancias, bloquear y volver a
seleccionar con el requisito anterior. No sustituir evidencias históricas.

Se mantienen 500 EUR simulados, 60 USD por acción y los demás límites.
No autoriza ampliar el universo, evaluar el holdout ni enviar órdenes.
