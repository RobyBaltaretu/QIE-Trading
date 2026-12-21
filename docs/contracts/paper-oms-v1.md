# QIE Alpaca paper OMS v1

## Intraday supervision (A4, research only)

Persist PENDING_CANCEL before DELETE. A transport failure requires reconciliation.
Only an identity-matched GET with cumulative quantity or a broker event confirms
cancellation. Recovery checks pending and same-session canceled entries. A late
fill can reopen the position and records FILL_AFTER_CANCEL. Snapshot quantities
and streamed fills overlap and must never be added together.

The offline intraday supervisor stores unique actions in shadow_actions. Run on
each simulated tick and restart. Cancel unfilled entries at TTL or close minus
15 minutes, whichever comes first. Hold protected positions until stop, target
or close minus five minutes. Confirm leg cancellations before proposing one
DAY limit sale. Simulation assumes a five-second quote TTL and at most USD 0.02
below bid rounded up to cents. These assumptions require validation. A flat
position and matching execution must be observed. At close minus two minutes
an unresolved position raises a simulated kill action. No network dispatcher
or heartbeat is enabled. Paper needs a continuous scheduler, owner permission,
verified broker observations and independent reconciliation before activation.


The first paper release is deliberately narrower than Alpaca's full API. It
permits one long, whole-share, regular-hours, day-limit bracket order. Whole
shares avoid assuming that advanced bracket behavior works with fractions.
The internal QIE limits remain EUR 1 risk and EUR 150 symbol exposure under ADR-0010, with a separate USD 150 per-share ceiling under ADR-0009. Check EUR exposure before rounding.

Every order binds a certified recommendation, risk decision and durable risk
reservation. A user permit must contain the exact recommendation hash prefix,
expires after five minutes and authorizes only that order. The deterministic
`client_order_id` is derived from the immutable intent.

The SQLite/WAL OMS records an append-only SHA-256 event chain. It handles an
ambiguous submit timeout by entering `SUBMISSION_UNKNOWN`; callers must query
Alpaca by `client_order_id` and reconcile, never blindly resubmit. Partial
fills are accumulated and execution IDs are globally deduplicated.

After acknowledgement, the entry is still `UNVERIFIED` until a read-only
lookup by broker order ID with `nested=true` returns exactly one take-profit
and one stop-loss leg. QIE verifies group ID, group role, symbol, quantity and
the exact intended prices before binding those legs. Stream events for exit
legs are associated by Alpaca's `group_id` and `group_role`; a leg client ID is
never assumed to equal the entry client ID. A missing, changed or failed exit
leg yields `BRACKET_PROTECTION_UNVERIFIED` or `PROTECTION_ERROR`.

Only `https://paper-api.alpaca.markets` is accepted. Network execution, owner
paper authorization and PAPER mode are independent fail-closed gates. Live
trading remains forbidden.

Primary references:

- [Alpaca Get Order by ID](https://docs.alpaca.markets/us/reference/getorderbyorderid-1)
- [Alpaca order group fields](https://docs.alpaca.markets/us/changelog/2026-10-08-order-group-db02af7)

## A5 settlement

Recovery marks closed brackets SETTLEMENT_PENDING until one exit execution,
a flat broker position observed within five seconds, point-in-time USD/EUR FX
at execution and explicit round-trip fees in EUR cents are available. Net EUR
cents are rounded down. The execution ID deduplicates settlement. A second
exit for the same recommendation blocks reconciliation. A retry may finish
releasing the matching reservation after the ledger commit. The two stores
remain separate until C4. A mark uses the latest bid before costs and expires
after five seconds. The CLI has no authenticated cost/position provider yet.
Multiple partial exits and independent closing sales remain unsupported.

## QIE-AUD-606 / comprobacion independiente

La tarjeta y la entrega al OMS incluyen eur_per_usd y fx_source_hash del sizing validado.
Para una accion, ambos recalculan el nocional en centimos EUR (HALF_UP) y el riesgo
(CEILING del stop mas el mayor entre 25 % del stop y dos ticks, mas 5 centimos de costes).
Una diferencia de un centimo bloquea la entrada. El hash identifica la fuente, su
autenticidad y vigencia se verifican por separado antes de la autorizacion operativa.

## QIE-AUD-610 / continuidad del estado

El operador usa la carpeta de datos locales del perfil del sistema. Una ruta alternativa
o redirigida bloquea la apertura. La primera apertura sin eventos OMS registra el mismo
identificador aleatorio en OMS y riesgo. Si hay actividad OMS sin marcador o falta una
de las identidades, detener el arranque y reconciliar la pareja con las evidencias del
broker antes de restaurar una copia coherente. No borrar archivos ni regenerar el marcador.
El kill switch puede escribir la parada independientemente del estado del OMS.
La identidad detecta sustituciones de un solo libro. Una copia antigua de ambos o la
reescritura del historial exige un anclaje externo de la cabeza, pendiente.

## QIE-AUD-405/601 / liquidacion de una salida en varias ejecuciones

La orden sigue siendo de una accion entera. Se exige una sola pata ejecutada y una
lista ordenada de evidencias, una por execution_id, con FX vigente en cada evento,
costes individuales y confirmacion final reciente de posicion cero. El primer fill
parcial detectado en recuperacion bloquea nuevas entradas. No se suelta la reserva
hasta conciliar cantidad, promedio y todas las ejecuciones en la misma sesion.
El ledger usa como clave el ultimo execution_id y verifica todos los anteriores bajo
el bloqueo de escritura. Se redondea una vez el neto agregado hacia menos infinito.
El cierre propio y las discrepancias REST/stream requieren reconciliacion independiente.

## QIE-AUD-402/602 / supervision en simulacion

El preflight rechaza entradas con caducidad posterior al cierre menos 15 minutos.
run_session recibe un calendario y observaciones en memoria, revisa el OMS cada
segundo y persiste shadow_heartbeat. Una pausa de mas de cinco segundos bloquea
la sesion. A cinco minutos del cierre solicita cancelar las patas y espera
confirmacion antes de simular la venta limitada. Sin confirmacion de posicion
cero a dos minutos del cierre registra una parada simulada. Ninguna accion
de esta tabla se entrega al broker. El bucle no arranca con el panel.

## QIE-AUD-405 / entrada con mensajes perdidos

El delta qty/price de cada execution_id se conserva por separado de filled_qty
y filled_avg_price de la orden. El acumulado mas alto prevalece sin sumar ambas
fuentes. A igualdad de cantidad se exige el mismo precio medio. Un estado filled
con cantidad parcial sin datos acumulados bloquea readiness hasta reconciliar.
La primera identidad del broker y su fill se registran en la misma transaccion.

## Cierre propio de investigacion

La observacion de salida debe incluir cantidad de una accion, precio compatible
con el limite y client_order_id del cierre. Se exige confirmacion anterior al
cierre de mercado, posicion cero y ninguna orden restante. Si una pata se
ejecuta despues de emitir la salida, se exige reconciliacion con parada.
settle_shadow_close persiste solo en shadow_settlements con identificadores
unicos de ejecucion e intent. No modifica saldos, reservas ni permisos paper.

## Supervisión contable de investigación

Cada iteración de run_session con posición ejecutada necesita ShadowAccounting
para completar la sesión. Las cachés de FX y pruebas de ejecución se indexan por
intent_id. La marca en céntimos EUR usa el bid observado hace 0 a 5 segundos,
la cantidad restante conciliada y el cambio validado. Es bruta, sin tasas de salida
hipotéticas. El consumidor debe comprobar quote_at y checked_at antes de mostrarla.
UNAVAILABLE, PENDING y SETTLED carecen de marca abierta. FLAT por sí solo no
acredita liquidación. Al cierre se exige la prueba de cada ejecución, incluidos
costes explícitos, aunque sean cero. Las salidas bracket usan el mismo cálculo que
el ledger de riesgo. Cierre propio y bracket escriben solo en la base de simulación.
Se valida cada ID, también los parciales previos. Un conflicto bloquea la sesión.
