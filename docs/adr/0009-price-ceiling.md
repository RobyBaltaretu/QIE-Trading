# ADR-0009 | Precio máximo de una acción

20/12/2026. Aprobada por el propietario la subida del tope adicional de
60, con la elección del importe delegada al responsable técnico. Se aplica
en USD, la moneda original de ese control. Solo sustituye el máximo adicional
del ADR-0006. Ningún permiso para transmitir órdenes.

## Decisión

Elevar de 60 a 150 USD el límite por acción. Es una cifra redonda que
incluye los 134,70 USD observados para NVDA en la muestra del 18 de diciembre
si el presupuesto en EUR lo permite. No se dimensiona contra el saldo de
Alpaca. La exposición por símbolo continúa en el 25 % de 500 EUR, 125 EUR.

Para una acción, el techo de apertura es el menor entre 150 USD y 125 EUR
divididos por el tipo válido en EUR por USD, truncado al centavo. La tasa
de referencia del 18/12, disponible a partir del 19/12, era 0,934230194320.
Con esa representación decimal el techo conservador es 133,79 USD. No aplicar
ese tipo retroactivamente ni inferir que NVDA fuese elegible. El sizing usa
el saldo de exposición disponible. Comprobar el importe sin redondear en
recomendación y OMS antes de aceptar los céntimos declarados.

Conservar una acción entera, 1 EUR de riesgo, 2 abiertos, pérdidas 3/6,
drawdown 10/20, sector 250 y bruto 400 EUR. Sin cambios en capital, universo,
holdout o permisos. Regenerar selecciones y evidencias antes de certificar.
El ledger monetario conserva los límites en euros y su identidad. Ante un
desacuerdo entre componentes bloquear la entrada y revisar la política.
