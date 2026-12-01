# QIE Alpaca paper OMS v1

The first paper release is deliberately narrower than Alpaca's full API. It
permits one long, whole-share, regular-hours, day-limit bracket order. Whole
shares avoid assuming that advanced bracket behavior works with fractions.
The internal QIE limits remain EUR 1 risk and EUR 50 symbol exposure.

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
