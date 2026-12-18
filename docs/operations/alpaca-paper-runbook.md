# QIE Alpaca paper first-order runbook

**Capital transition hold (2026-12-03):** The owner selected EUR 1,000 of
simulated capital and EUR 750 per symbol in ADR-012. The code stages these
limits, but Central Brain formal approval is pending and the operator's owner
gate remains false. Do not use the release steps below until the ADR is
approved, the policy is activated and a fresh readiness review passes.

## Invariants

- `api.alpaca.markets` is forbidden. Only `paper-api.alpaca.markets` is valid.
- Network is disabled by default. Credentials are never logged and are stored
  only in the user-scoped Windows DPAPI file outside the repository.
- `RESEARCH_ONLY` may issue allowlisted GET requests when network access is
  explicitly enabled. It cannot POST or DELETE.
- The first release is one whole-share, long, regular-hours day-limit bracket.
- The internal QIE ledger, not Alpaca buying power, controls exposure. The
  staged v2 reference is EUR 1,000; activation remains blocked as above.
- A timeout after POST is `SUBMISSION_UNKNOWN`; never submit again. Query by
  `client_order_id` until reconciled or invoke the kill-switch runbook.

## Capture and dry-run

Run the commands from the QIE repository root with its Python environment.
Install `requirements-paper.txt` in the QIE environment to enable WebSockets.
Use `qie-paper/operator_cli.py credentials-set` to enter Paper keys in the
local terminal and `credentials-status` to verify that DPAPI can read them.
The dashboard's **Mercados** view collects five-symbol IEX bid/ask quotes with
GET only. Unlock that view using the local code from
`qie-paper/operator_cli.py operator-access-show`; it remains in browser memory
for the tab. Anonymous `/api/quotes` requests are rejected. The last snapshot
is `quote-observation.json` and the append-only, hash-chained series is
`quote-observations.sqlite3` under the local runtime root. Both are research
evidence only: stale, one-sided or crossed quotes cannot authorize orders;
IEX is not NBBO. Verify account entitlement and remote display rights before
sharing any market data beyond the owner.

1. Run `qie-paper/operator_cli.py alpaca-validate-readonly --symbol SPY`.
2. Use `qie-research/operator_cli.py fetch-calendar` for the evaluation period,
   `fetch-ecb-fx` for FX, and the `availability-observe` /
   `availability-status --finalize` commands during regular sessions.
   With the local dashboard running, its research supervisor refreshes an
   exhausted calendar automatically and starts a bounded five-symbol availability
   collector during a verified regular session. Check
   `qie-paper/operator_cli.py research-status` or `/api/research-progress`.
   A symbol pauses after three failed bar-availability attempts in one session;
   successful observations of other symbols are still retained. Check each
   symbol's count and five-session coverage before certification.
3. Use `qie-paper/operator_cli.py stream-observe --symbol SPY --duration-seconds 180`
   during a verified regular session. The command stores the observation and the
   SQLite event ledger. The dashboard reads current health while the service
   runs. A completed observation has no active stream. The dashboard supervisor
   now also starts the five-symbol stream automatically while the verified
   session is open; it never submits orders. The Windows logon task installed
   by `qie-paper/install-autostart.ps1` keeps the dashboard running after a
   restart while the same user is signed in.
   After an interrupted or lagged historical response, run
   `py -3 qie-paper/operator_cli.py stream-repair-gaps` outside an active
   stream session. It issues only Alpaca IEX GET requests, closes only gaps
   covered by exact one-minute bars, partially repairs verified IEX subranges,
   and reports unresolved minutes. `stream-probe-gaps` saves a read-only,
   hashed diagnostic artifact without changing the ledger. The live
   stream retries incomplete historical responses on subsequent bars without
   disconnecting or treating the unresolved gap as healthy.
   Use `py -3 qie-paper/operator_cli.py quote-quality` to review only fresh,
   distinct regular-session quotes from the verified calendar. Its sample
   threshold is diagnostic and never opens a trading gate.
4. Freeze the eligible bundle with `fetch-historical-certified`. Generate the
   batch with `pipeline-generate-batch` using the bundle, registered calendar,
   daily liquidity and catalyst evidence. Include a UTC `available_at` and a
   source hash for each universe and catalyst row, including a reported absence
   of a catalyst. An unobserved catalyst is unknown. Run `quant-evaluate-batch`
   with --input pointing to the v2 output and the same --dataset-dir,
   --calendar-evidence, --universe-evidence, --fx-evidence, --evidence-root,
   --catalyst-evidence and --benchmark. Use the same listing index for both runs.
   See [daily evidence](../contracts/daily-universe-v1.md) for the required history.
   Use only development bundles. The CLI regenerates all series. Automatic
   holdout evaluation is disabled pending approval of the B3 protocol.

The local integration check is
`python -m unittest discover -s tests -p test_qie_paper_orchestrator.py -v`.
It verifies five simulated broker GET calls and an isolated OMS entry in
`PREPARED` with zero POST calls. A preview preflight cannot authorize a
submission. For the authenticated dry-run, use
`qie-paper/operator_cli.py paper-dry-run --proposal <proposal.json>` while
observing the proposal symbol. Supply the fields of `paper_orchestrator.Proposal`
with ISO-8601 timestamps and the matching registered strategy metrics hash.
The command persists the preflight and payload hashes and uses copies of the
reservation and OMS state for the simulated steps.

The batch uses complete calendar sessions, one eligible candidate per strategy
per session and two frozen parameter neighbors. The limit replay models fills
from eligible bar opens and uses only completed bars at simulation expiry.
Queue position, intrabar fills and the difference between simulation expiry
and broker bracket lifetime remain execution-model validation items.

## Before a release

1. Verify the certified strategy/version and immutable recommendation hash.
2. Verify current account, asset, clock, orders and positions from the paper host.
3. Verify IEX stream health, zero gaps and fresh calendar/data snapshots.
4. Verify local/broker positions match, no open orders and no unknown submit.
5. After ADR-012 approval and activation, verify the durable risk reservation,
   EUR 5 risk and EUR 750 symbol cap for exactly one share.
6. Obtain the exact short-lived owner reply for that recommendation and rerun
   the execution preflight immediately before submission.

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
