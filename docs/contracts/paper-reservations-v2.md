# Reservas paper: caducidad de entrada y riesgo abierto

Estado: parcial, `RESEARCH_ONLY`. Este cambio no habilita envíos paper.

- `ACTIVE` sin intent se cuenta en el agregado hasta `expires_at`; después deja de consumir riesgo porque la entrada ya no puede vincularse.
- `BOUND` representa una intención aceptada que puede seguir viva. Consume riesgo y exposición bruta hasta que una transición terminal verificada la libere, incluso después de `expires_at`.
- La validación para una **nueva entrada** sigue rechazando una recomendación caducada. La persistencia del riesgo BOUND no extiende el plazo de entrada.
- Una reserva BOUND sin confirmación terminal permanece contabilizada. Fallar cerrado es preferible a liberar riesgo de una posición desconocida.

Pendiente A5/C4: transiciones `BOUND → OPEN → SETTLED`, vínculo al estado real del broker, `record_settlement`, liberación tras cierre/cancelación confirmados y atomicidad con OMS/ledger. La función `release()` actual aún no demuestra estado terminal; no debe llamarse desde una ruta automática de envío.

Regresión: E06 T04 crea reservas BOUND (el test original solo dejaba caducar ACTIVE y confundía ausencia de entrada con posición abierta); antes acepta 4 reservas y 400 céntimos de riesgo, después acepta 2 y 200 céntimos. `tests/test_qie_paper_reservations.py` verifica también que una ACTIVE caducada puede dejar espacio sin bloquear indefinidamente.
