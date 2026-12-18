# ADR-0007 | Elegibilidad con una acción entera

Estado propuesto. Pendiente de aprobación escrita. No modifica la política vigente.

ADR-0003 exige fractionable y el mandato B4 solicita retirar ese requisito.
ADR-0004 y ADR-0006 limitan cada orden a una acción entera. Se propone que
fractionable=false deje de excluir un activo solo cuando la cantidad sea
exactamente una acción entera. Conservar el campo en la evidencia del broker.

Aplicar conjuntamente en policy, universe, preflight y validación de snapshots.
Antes de activar, verificar que una acción de activo activo y negociable con
fractionable=false pasa exclusivamente este filtro, que cantidades distintas
de uno y activos no negociables siguen bloqueados y que no cambian riesgo,
capital, precio máximo, universo autorizado ni permisos. Regenerar evidencia
de selección tras aprobar. Revertir al filtro anterior ante discrepancias.
Sin autorización de ampliación del universo, paper ni live.
