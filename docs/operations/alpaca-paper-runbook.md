# QIE Alpaca paper first-order runbook

## Invariants

- `api.alpaca.markets` is forbidden. Only `paper-api.alpaca.markets` is valid.
- Network is disabled by default. Credentials are never logged and are stored
  only in the user-scoped Windows DPAPI file outside the repository.
- `RESEARCH_ONLY` may issue allowlisted GET requests when network access is
  explicitly enabled. It cannot POST or DELETE.
- The first release is one whole-share, long, regular-hours day-limit bracket.
- The internal EUR 200 ledger, not Alpaca buying power, controls exposure.
- A timeout after POST is `SUBMISSION_UNKNOWN`; never submit again. Query by
  `client_order_id` until reconciled or invoke the kill-switch runbook.

## Before a release

1. Verify the certified strategy/version and immutable recommendation hash.
2. Verify current account, asset, clock, orders and positions from the paper host.
3. Verify IEX stream health, zero gaps and fresh calendar/data snapshots.
4. Verify local/broker positions match, no open orders and no unknown submit.
5. Verify the durable risk reservation, EUR 1 risk and EUR 50 symbol cap.
6. Obtain the exact short-lived owner reply printed for that recommendation.

## Submit and reconcile

The OMS writes `PREPARED` and `SUBMIT_STARTED` before POST. A valid response is
matched on `client_order_id` and recorded as acknowledged. Any connection loss
after POST moves to `SUBMISSION_UNKNOWN`; use Alpaca's
`GET /v2/orders:by_client_order_id` endpoint. A definitive 4xx becomes rejected.

Acknowledgement is not proof that the position is protected. Immediately fetch
`GET /v2/orders/{broker_order_id}?nested=true`; verify the group and both exact
exit legs before treating the bracket as reconciled. Until then, block any new
paper release. Exit-leg stream events must match the verified `group_id`, role,
broker ID and leg client ID.

Trade-update execution IDs are deduplicated and partial fills accumulated. The
broker order/position snapshot must be reconciled after every update and after
restart. Any mismatch activates no-trade and requires operator review.

## Emergency

Activate the durable kill switch, stop new recommendations, reconcile the
order by client ID, cancel only the identified open paper order if safe, and
verify positions. Do not retry POST and do not switch endpoints.
