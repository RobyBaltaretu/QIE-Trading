# ADR-0010 | Exposición máxima por símbolo

21/12/2026. Aprobada por escrito por el propietario para QIE.
«Sí, 150 USD y 30 % por símbolo (150 €)».

## Decisión y alcance

Sustituir el 25 % de ADR-0006 por el 30 % de 500 EUR simulados.
Mantener el tope adicional de 150 USD por acción de ADR-0009. En apertura
sin exposición previa, tomar el menor entre 150 USD y 150 EUR divididos
por el tipo en EUR por USD, truncado al centavo. Con 1,10 EUR por USD
el máximo baja a 136,36 USD. Exigir FX válido y comprobar el presupuesto
restante antes de redondear. Una acción entera como máximo.

La concentración potencial aumenta en 25 EUR por símbolo. Dos posiciones
de 150 EUR del mismo sector excederían el máximo de 250 EUR. Mantener el
bruto de 400 EUR y cuatro posiciones como máximo. Riesgo 1 EUR por entrada,
2 abiertos, pérdidas 3 diarias y 6 semanales, drawdown 10/20 EUR.
No cambia el colchón de gap del 25 % ni el resto de controles.

Regenerar las selecciones de apertura con la nueva huella de política,
incluso si domina el techo USD. Conservar el ledger y los saldos existentes.
Para revertir, restaurar la política anterior por decisión del propietario
y regenerar evidencias. No ampliar el universo ni autorizar envíos.
