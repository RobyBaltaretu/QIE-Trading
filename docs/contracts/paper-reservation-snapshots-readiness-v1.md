# QIE paper reservation, broker snapshots and readiness v1

The paper risk ledger reserves the exact recommendation and risk decision in a
SQLite/WAL transaction. It enforces EUR 1 per trade, EUR 2 aggregate open risk,
EUR 50 per recommendation and EUR 160 gross exposure. Before POST, the intent
must match an active, unexpired reservation; an intent can then be bound once.

Alpaca account, asset, clock, open-order and position responses are parsed
strictly into preflight snapshots. Missing booleans, invalid numerics,
duplicate positions or local/broker quantity differences fail closed.
Every raw HTTP response is SHA-256 hashed and that hash is carried into the
snapshot. The broker preflight collector performs only the five allowlisted
GET requests and derives expected USD notional from price times quantity.

`RESEARCH_ONLY` may enable the network for allowlisted reads so credentials and
paper-account state can be checked. It can never submit or cancel. POST and
DELETE require mode `PAPER`, explicit network enablement and the separately
recorded owner paper authorization.

The readiness snapshot names every required component and blocker. Current
code can be mechanically ready while the overall result remains blocked by
missing credentials, real datasets, quantitative certification or owner paper
authorization. No blocker may be converted into a warning.

The shadow integration test uses synthetic evidence and an injected HTTP
sender. It verifies mechanics and persistence only. It is not a profitability
claim, a quantitative certification or a broker connectivity test.
