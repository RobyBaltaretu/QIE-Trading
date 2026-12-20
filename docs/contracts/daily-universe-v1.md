# B4 | Daily selection for development replay

Both batch commands take the same content-addressed artifacts. Use the
calendar covering the dataset and 60 earlier sessions, the ECB snapshot
from fetch-ecb-fx, and the root containing listing-history.sqlite3.
The CLI rejects static symbol metrics. The Python static path is retained
for isolated audit fixtures. Do not mix static metrics and daily screens.

The --universe-evidence file is an artifact_io.persist artifact. Its schema
is qie.daily-liquidity.v1. The sessions object is keyed by ISO session date
and then by every dataset symbol except the benchmark. Each value carries
asset_id, sector, leveraged_or_inverse, observed_at and history. Supply the
same underlying asset identity throughout its history. History contains
exactly the previous 60 calendar sessions in ascending order. Each row has
session, available_at, close_usd, dollar_volume_usd, spread_bps, volume_hash
and quote_hash. Numeric inputs are positive decimals. Times require UTC
offsets. Daily volume and quote digests refer to distinct source types.
Do not substitute zero or inferred spreads for missing quotes.

The selection uses the last completed close, median daily dollar volume
and median of daily spreads, the pinned directory available by the open
and the ECB rate under the D+1 availability convention. Same-day metadata
must be available at or before the open. Missing coverage blocks the batch.
Valid exclusions produce NO_TRADE and per-session reasons in all variants.
Entry prices are checked again against the screen. Incomplete benchmark
or candidate bars block a daily replay, including an excluded symbol.

Batch evidence binds the selection, FX and liquidity digests. Both generation
and verification rebuild the selection. The hash verifies content identity,
not the truth of upstream observations. Raw volume aggregation,
corporate-action continuity and independent vendor reconciliation remain
open. These batches are development-only and cannot certify a strategy.
Do not backdate today's directory or use official holdout data.

## IEX quote evidence

Run the following on a completed development session with the same calendar
and runtime used for batch generation. Never use an official holdout session.

```text
python -I qie-research/operator_cli.py daily-spreads --calendar-evidence PATH --session YYYY-MM-DD
```

The report is a research diagnostic. Use the symbol's quote_hash and
spread_bps on its historical row. The CLI regenerates both from the local
read-only quote ledger during batch creation and verification. Each batch
reads a single SQLite snapshot and validates the hash chain. It checks feed,
symbol order, market hours and the chronology of event and receipt. It
recomputes spread from bid and ask, checks sizes and excludes quotes older
than 30 seconds, future timestamps, duplicates, zero spreads and invalid or
missing quotes. A conflict at one timestamp or a mismatch with the supplied
values blocks replay. The median uses distinct positive spreads rounded to
four decimal places before aggregation. Each digest includes only accepted
event hashes, the symbol, session bounds, feed and freshness limit.

An empty sample has null spread and digest. A nonempty sample can still be
sparse or biased. No coverage or cost certification follows from this report.
IEX is not NBBO. Previous records retain their original capture timestamps.
New collector records use requested_at before the GET and captured_at after
receipt. The panel cannot label a future-at-receipt observation as fresh.
