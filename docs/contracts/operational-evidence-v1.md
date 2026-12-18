# QIE operational evidence v1

Status: implemented locally; empirical evidence remains pending.

## Sources and point-in-time rules

- Exchange sessions come from Alpaca Trading API `GET /v2/calendar` and are
  converted to strict `XNYS` UTC intervals. Every raw response hash is bound to
  the calendar snapshot. Alpaca documents the paper route at
  <https://docs.alpaca.markets/us/v1.4.2/reference/getcalendar-1>.
- USD/EUR comes from the official ECB historical XML feed. ECB quotes USD per
  EUR; QIE stores EUR per USD. A rate dated `D` becomes usable only at
  `D+1 00:00 UTC`, which is deliberately later than the ECB's usual publication
  at around 16:00 CET. See
  <https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html>.
- Universe selection is deterministic. A symbol must pass the approved active,
  tradable, exchange, history, price, dollar-volume and spread
  gates. Leveraged and inverse products are excluded. Ranking is median dollar
  volume descending, median spread ascending, then symbol.
- ADR-0007 retains the mandatory boolean fractionable in broker evidence.
  False is eligible for the sole supported quantity of one whole share.
  Rebuild selection under the new policy hash. Paper preflight v3 requires
  explicit quantity, binds it to the release and rejects v2 attestations.
  All other quantities return ONE_SHARE_LIMIT or fail input validation.
- Bar availability is not inferred from documentation. The collector must start
  no later than the end of the target five-minute bar, observe at least one
  absence, then the first presence with a polling gap no greater than ten
  seconds. Qualification still requires 100 observations over five sessions.

## Durable readiness registry

Operational artifacts are content-addressed JSON or dataset manifests. Their
status is appended to local `readiness.sqlite3` in WAL/FULL mode with a SHA-256
chain. A gate is ready only when:

1. the latest event has the exact allowlisted status;
2. its artifact exists and its bytes match the recorded hash; and
3. time-bounded evidence such as stream health or preflight has not expired.

The registry cannot grant live trading. QIE remains Alpaca Paper only and
requires a separate short-lived owner permit for each exact recommendation.

## Operator commands

Commands write outside Git under `%LOCALAPPDATA%\QIE` by default.

```powershell
py -3 qie-research/operator_cli.py fetch-ecb-fx
py -3 qie-research/operator_cli.py fetch-calendar --start 2026-12-01 --end 2027-01-31
py -3 qie-research/operator_cli.py availability-observe --symbol SYMBOL --event-start TIMESTAMP_Z
py -3 qie-research/operator_cli.py availability-status
py -3 qie-research/operator_cli.py availability-status --finalize
```

`availability-observe` is a scheduled command: it must be launched before the
target bar closes. Starting late fails closed rather than fabricating a bound.
