# QIE paper recommendation and preflight v1

A paper recommendation is releasable only when one immutable candidate binds a
quantitative gate pass, positive confidence interval, at least 300 effective
trades, profit factor of at least 1.3, drawdown no greater than 10 R, stressed
cost pass, current regime/data/features, risk decision and durable reservation.
It also requires the separate paper-program authorization.

The first-order preflight then checks credentials are present without exposing
them, the exact Alpaca paper host, active/unblocked account, current asset
eligibility, open clock through expiry, healthy IEX stream, zero data gaps,
fresh account/asset/clock snapshots, broker/local position agreement, no open
orders, no ambiguous submissions and an inactive kill switch.

Any failed gate produces `NO_TRADE` or `NOT_READY`; there is no warning-only
path. A ready report still does not submit. It must be followed by the exact,
short-lived owner permit and the OMS transition.

## QIE-AUD-907 / preflight v2

Solo se admite en el OMS un informe firmado con HMAC-SHA256. La clave se deriva
con el dominio QIE/preflight/v2 de la clave del permiso. El ensayo usa una clave
efimera y el bit preview_only firmado. La firma incluye los hashes ordenados de
cuenta, activo, reloj, ordenes y posiciones, la entrada completa, la recomendacion
liberada y el resultado. Una evaluacion sin firma solo sirve para diagnostico.
El colector y el transporte son parte de la frontera de confianza. La firma local
no acredita por si sola la autenticidad del broker. C5 sigue bloqueado.
