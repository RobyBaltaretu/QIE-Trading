# ADR-0006 | Capital simulado de 500 EUR

Aprobado por escrito el 17 de diciembre de 2026 con todos los limites indicados. El cambio
solicitado afecta exclusivamente a la referencia interna de QIE para Alpaca Paper.
No modifica el saldo del broker, no implica ingreso ni concede permiso de envio.

## Decision y efecto

Sustituir el capital de 200 EUR de ADR-0003 y ADR-0004 por 500 EUR. Mantener
todos los limites de riesgo absolutos y los porcentajes de exposicion.
ADR-0005 permanece retirado. El cambio no altera la seleccion de estrategias.

| Control | Actual | Propuesto |
|---|---:|---:|
| Capital de referencia | 200 EUR | 500 EUR |
| Riesgo por operacion | 1 EUR | 1 EUR |
| Riesgo abierto total | 2 EUR | 2 EUR |
| Perdida diaria / semanal | 3 / 6 EUR | 3 / 6 EUR |
| Pausa / parada por drawdown | 10 / 20 EUR | 10 / 20 EUR |
| Exposicion por simbolo (25 %) | 50 EUR | 125 EUR |
| Exposicion por sector (50 %) | 100 EUR | 250 EUR |
| Exposicion bruta (80 %) | 160 EUR | 400 EUR |

Mantener cuatro posiciones como maximo, una accion entera, solo compras largas
en horario regular, bracket DAY limit sin overnight, hasta 25 simbolos y
presupuesto mensual cero. Conservar el tope adicional de 60 USD por accion.
El techo efectivo de precio es el menor entre 60 USD y 125 EUR convertidos
con FX valido. Incrementar el capital no garantiza mas entradas ni rentabilidad.

## Activacion y regresion

Politica y ledger v4. Se mantienen los bloqueos de envio. Revisar contratos,
panel, sizing, gateway, reservas,
OMS y pruebas. Verificar los limites inclusivos y el rechazo al superarlos por un
centimo. Comprobar presupuesto restante con posiciones abiertas y FX adverso.
Invalidar toda evidencia dependiente de la politica previa antes de certificar.

Los libros v2 o v3 vacios sin firma previa admiten alta en v4. Un libro ya
firmado exige reconciliacion independiente, incluso vacio. Migrar solo despues de comprobar OMS, reservas e historial de riesgo vacios
y verificar la identidad y firma originales. No sobrescribir una cabeza firmada,
eventos, permisos, perdidas ni una parada. Si hay actividad o evidencia ausente,
bloquear y exigir reconciliacion independiente. Una vuelta atras tambien requiere
evidencia y aprobacion. No modificar el holdout oficial.
