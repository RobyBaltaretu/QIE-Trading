# QIE Risk Gateway v2 integration contract

Status: Stage 1 A3 safety integration. `RESEARCH_ONLY` remains mandatory.

`paper_orchestrator.prepare` requires an immutable `RiskSnapshot` and invokes
`gateway.evaluate` before sizing or reserving. Missing snapshots, a mismatched
symbol/side/entry/stop/target/time, and every verdict except `PASS_RESEARCH`
block preparation. The gateway decision and its snapshot hash contribute to
`risk_decision_hash`; `PASS_RESEARCH` is never supplied as a literal. The
intraday quote TTL is 10 seconds. A kill switch produces `BLOCK`; a stale
quote produces `NO_TRADE`. Neither verdict can create a reservation.

The operator's local dry-run reads an integrity-checked IEX quote cache,
verified calendar, stream health, risk ledger and quantitative gate to compose
the snapshot. It currently has **no verified halt/trading-status feed** and
therefore sets `trading_status=UNKNOWN`. This deliberately blocks the
operator path until C2 supplies authenticated statuses and a test proves that
halts are blocked. A synthetic unit fixture may mark a symbol `OPEN`; this
does not authorize an order or prove production readiness.

Remaining controls: A6 prospective loss budgets, A8 signed one-use owner
permit, A9 independent kill switch, C2 halt statuses, C4 transactional
readiness and C5 broker-backed state. The gateway's research verdict is not a
paper capability. No paper POST is permitted by this contract.

Entries require LONG and quote age strictly below 10 seconds. Callers may shorten the TTL only.

## QIE-AUD-907 y 610 / continuidad del libro financiero

El operador usa una clave DPAPI exclusiva en QIE/secrets/risk-key.dpapi y una
cabeza HMAC-SHA256 en QIE/evidence/anchors/risk.head, fuera de QIE/runtime.
Se firman politica, capital, identidad de libro, cabeza y contador. Solo se permite
alta con historial vacio. La escritura reemplaza la cabeza bajo BEGIN IMMEDIATE
antes del COMMIT. Un fallo entre ambas operaciones bloquea la siguiente validacion.
Los lectores verifican la misma evidencia dentro de su snapshot. La parada escribe
primero el latch independiente, incluso si la verificacion posterior falla.

Si falta evidencia, hay actividad previa sin ancla o las firmas difieren, detener el
arranque. Conservar SQLite, WAL, claves y evidencia. Reconciliar ejecuciones,
posiciones, perdidas y parada con los registros independientes antes de restaurar.
No regenerar firmas de un historial no verificado ni levantar la parada. Sigue
pendiente una copia independiente contra rollback simultaneo y la reanudacion firmada.

## QIE-AUD-615 / reservas exclusivas de investigacion

qie.risk-reservation.v2 incluye RiskSnapshot y un digest de la solicitud y la
decision recalculada. Se verifica al reservar, autorizar y reconstruir. El TTL
de la autorizacion no supera el de la cotizacion. Un evento v1 sin evidencia
requiere revision y no se migra automaticamente. Este hash no autentica al
emisor. Estas reservas no autorizan ordenes ni sustituyen el sizing de cartera.

## Vigencia de reserva y liquidación

La entrada ACTIVE admite vinculación desde issued_at inclusive hasta expires_at
exclusive. BOUND cuenta hasta liquidación, incluso después de caducar la entrada.
Cada nueva reserva comprueba integridad antes de excluir liberadas y caducadas,
riesgo abierto, nocional total y cuatro plazas de la política vigente dentro de
BEGIN IMMEDIATE. Liberar una BOUND exige estado CLOSED del OMS, identificador
de reserva coincidente y un único asiento verificado para esa recomendación
con la intención y todas las ejecuciones de salida en orden. Una intención sola
no basta. El riesgo permanece reservado si falla la comprobación. La integridad
por fila no impide eliminar registros o recalcular hashes. Sigue pendiente C4.
