# ADR-0004: controlled Alpaca paper program authorization

- Central Brain decision: ADR-009 APPROVED v2
- Approved at: 2026-12-01
- Scope: QIE only

The owner authorizes development and eventual execution of QIE Paper v1 on
Alpaca Paper. The authorization is conditional and does not itself release an
order. Live trading remains forbidden.

Paper v1 is long-only, regular-hours, one whole share and a day limit bracket.
It uses the internal EUR 200 ledger and the limits in ADR-0003. Every order
still requires all quantitative and operational gates, an active durable risk
reservation, a fresh broker preflight and the exact short-lived owner permit
for that recommendation.

Missing credentials, an uncertified strategy, stale or incomplete data, stream
degradation, inventory mismatch, unknown submission, loss stop, kill switch or
any failed integrity check produces `NO_TRADE` or `BLOCK`.

This decision does not authorize live trading, integration with KOGNIT or
Ballenas, fractional paper orders, shorts, margin expansion or bypassing the
Risk Gateway.
