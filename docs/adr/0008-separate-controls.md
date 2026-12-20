# ADR-0008 | Controles estadísticos y financieros separados

Aprobado por escrito el 20/12/2026. Corresponde a ADR-023 de Central Brain.
El propietario respondió «Apruebo» a la propuesta de separar los dos controles.
Esta decisión no modifica las barreras de admisión de una estrategia, los
límites de riesgo, los permisos ni el protocolo del experimento B3.

## Decisión

Mantener E03 original como diagnóstico con 640 sesiones y publicar tanto la
frecuencia de intervalos positivos como la de aceptación financiera. La
probabilidad de superar todos los filtros no mide la potencia del contraste
de esperanza. La [cota de supervivencia](../research/e03-capacity.md) muestra
por qué no se debe exigir 80 % de admisión al control binario original.

Prerregistrar y evaluar por separado la detección de ventaja bajo el contraste
agregado y la admisión de un control compatible con las restricciones de PF,
drawdown y costes. Conservar los controles negativos, corrección por familia,
mínimo de 300 operaciones, estrés de costes, trazabilidad y vecinas. Ambos
informes son obligatorios. Ningún control sintético certifica una estrategia.
Una metodología fallida se informa sin ajustar retrospectivamente parámetros.
La réplica con barras y la aprobación del protocolo B3 continúan pendientes.
