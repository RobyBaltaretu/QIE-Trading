# QIE backtest contract v2: separate entry and holding horizons

Status: research implementation, not strategy certification. Replaces the
timeline semantics of `backtest-v1`; prior replay metrics cannot be reused.

`TradePlan.entry_valid_until` is the latest permissible entry time. It does
not close an already filled position. A candidate entry must begin after
signal latency and before both `entry_valid_until` and `flat_by`; a limit
entry additionally needs a complete bar before the entry cutoff. If no entry
qualifies, the result is `ABSTAIN/NO_ENTRY`.

`TradePlan.flat_by` is mandatory and comes from a verified regular-session
close minus five minutes: 15:55 ET on a full day, 12:55 ET on a 13:00 ET early
close. The replay exits a filled position on the first stop or target event,
or at the opening price of the bar beginning exactly at `flat_by`. It returns
`COMPLETED/FLAT_BY` for that time exit. If bars do not show the deadline at an
exact boundary, the path abstains with `DATA_INCOMPLETE`; it never uses the
closing price of a bar that finishes after the deadline.

The paper OMS already defines the same deadline in `oms.flat_by`. A4 must
bind the verified session close to each order intent and implement durable,
idempotent entry cancellation and position flattening. Until then, replay and
paper execution are **not** equivalent and A2/QIE-AUD-100/200/308 remain
partially resolved. Neither this contract nor synthetic regressions establish
positive expectancy. B1 will separately correct limit fill mechanics and
per-order costs before any quantitative certification.

## Ventana de sesion compartida

session_window.from_close deriva el corte de entrada T-15, flat_by T-5 y
escalado T-2 del cierre verificado. Replay y preflight descartan una entrada
que caduque despues del corte. La caducidad no cierra posiciones abiertas.
Los resultados anteriores requieren regeneracion, sin acceder al holdout.
