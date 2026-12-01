# Risk Gateway contract v1 (research specification)

- Brain task: QIE-018
- Status: Draft
- Runtime availability: research validation only
- Broker access: none

## Reference implementation status

The first research-only deterministic core lives in
`trader-risk/gateway.py`. It defines immutable `QuoteSnapshot`,
`RiskSnapshot`, and `GatewayDecision` tuples, stable verdict/reason enums, and
a canonical snapshot hash. It has no I/O or order capability and cannot emit
`PASS_PAPER`. The implementation currently covers schema/mode, kill switch,
finite numerics, UTC timestamp ordering, TTL, spread, session/trading status,
known daily risk, evidence, and side-aware stop/target boundaries. Durable
reservation storage and external portfolio reconciliation remain unimplemented.

The atomic reference contract lives in `trader-risk/reservations.py`. It adds
immutable reconciled portfolio and reservation snapshots, a lock-protected
in-memory reservation book, strict idempotency, append-only events, expiry and
release, and a nonce/order/decision-bound research authorization consumed at
most once. The portfolio snapshot includes aggregated positions, open orders,
canonical collection hashes, and externally reserved cash/risk; inconsistent
hashes, duplicate aggregates, or reservation totals fail closed. This
deliberately does not choose SQLite or PostgreSQL, does not
persist across processes, and cannot submit an order. A durable adapter and
any paper capability remain pending separate architecture and owner approval.

Each in-memory ledger event now carries its immutable payload, payload hash,
previous-event hash and event hash. `verify_event_chain` detects inconsistent
mutation, insertion and reordering; when supplied a separately trusted head it
also detects tail truncation. `ReservationBook.rebuild` verifies and replays
the chain to reconstruct reservations, authorizations and one-use state after
a simulated restart. `ReservationStore` defines the
backend-neutral behavioral protocol a future durable adapter must preserve.
This verifies recovery semantics but is not evidence of cross-process
durability, database transaction isolation, or cryptographic authenticity: an
attacker able to rewrite the complete chain and its trusted head is outside
this reference implementation's protection.

## Purpose

The Risk Gateway is the exclusive authority that may convert a validated
recommendation into a future paper `OrderIntent`. It defaults to `NO_TRADE` and
must be the only component whose future paper deployment can reach an OMS.

## Input snapshot

The gateway receives one immutable, schema-versioned request containing:

- canonical recommendation and strategy version;
- signal decision time, expiry and invalidation levels;
- fresh market snapshot with source, event/receive time, sequence, bid/ask,
  trading status and quality flags;
- exchange session and strategy-window snapshot;
- portfolio/account snapshot with realized/unrealized PnL, equity, cash,
  positions, open orders and reserved risk;
- evidence snapshot with OOS provenance and cost assumptions;
- requested side, quantity/notional, order type and protective-order policy;
- user/risk profile version and correlation/concentration exposures.

Missing, unreadable, inconsistent, future-dated, stale, or unreconciled fields
are not replaced with plan defaults.

## Deterministic verdict

The response is one of:

- `PASS_RESEARCH`: valid recommendation; no order capability exists.
- `PASS_PAPER`: reserved for a separately approved paper runtime.
- `NO_TRADE`: ordinary abstention caused by evidence, regime, cost, freshness,
  liquidity, expiry, or limits.
- `BLOCK`: integrity, authorization, reconciliation, or safety invariant failed.

The response includes stable reason codes, human-readable reasons, evaluated
limits, snapshot hashes, `issued_at`, `expires_at`, and a unique verdict ID.
It never contains broker credentials.

## Required fail-closed checks

1. Schema and numeric validity: finite values, consistent units and side-aware
   inequalities, including equality at stop/target.
2. Clock/session: known exchange session, permitted strategy window, no hidden
   bypass when optional windows are null, explicit extended-hours entitlement.
3. Data: age within strategy TTL, non-future event time, non-crossed spread,
   acceptable quality, no silent fallback to a stale plan price.
4. Signal lifecycle: unexpired and not already through stop, target or
   invalidation; complete required bars and features.
5. Evidence: approved experiment/version, costs and regime compatibility;
   otherwise abstain.
6. Portfolio: broker-reconciled snapshot; unknown loss/risk blocks increases but
   may permit a bounded risk-reducing action.
7. Limits: per-trade, daily, gross/net, concentration, correlation, liquidity,
   order-count and pending-risk limits.
8. Concurrency: atomic reservation prevents two simultaneous passes from
   spending the same cash or risk budget.
9. Kill switch and mode: research can never emit `PASS_PAPER`; live is not a
   valid mode in v1.

## Future paper authorization

If paper mode is separately approved, `PASS_PAPER` produces a signed or
capability-protected authorization containing:

- canonical `order_intent_hash`;
- account, market-data and portfolio snapshot hashes;
- user/approver identity and policy version;
- nonce, `issued_at`, `expires_at`, one-use marker and atomic reservation ID.

The OMS must revalidate it immediately before submission. Any mutation, expiry,
price/inventory change beyond policy tolerance, reused nonce, lost reservation,
or reconciliation error invalidates it. An LLM confirmation string is not an
authorization.

## State and recovery

Intent, authorization, reservation, submission attempt, broker acknowledgement,
fills, cancels and reconciliation observations are append-only events.
`client_order_id` is idempotent and fills deduplicate on broker execution ID.
Ambiguous timeout remains `UNKNOWN` until broker reconciliation; it is never
blindly retried. Projections may be rebuilt from the ledger.

## Minimum adversarial acceptance matrix

- price at/beyond stop or target, both long and short;
- stale, future, absent, NaN/Inf and timezone-skewed quotes;
- crossed/zero spread and halted/closed market;
- null entry windows on weekend/holiday/overnight;
- incomplete, duplicate, reordered and out-of-session bars;
- unknown daily risk, stale account snapshot and concurrent reservations;
- expired/replayed/mutated authorization and wrong user or symbol;
- duplicate/partial/out-of-order fills, crash and ambiguous timeout;
- safe risk reduction while exposure-increasing actions remain blocked.

## Durable storage compatibility

The approved local adapter is `SQLiteReservationStore` using a local SQLite WAL
database. It and any future VPS adapter must preserve the `ReservationStore`
behavior and pass `tests/reservation_store_contract.py`. ADR-0002 records the
decision and migration gates. SQLite selection does not approve paper trading
or live trading.

The adapter exposes verified backup and restore operations. A backup contains a
consistent SQLite snapshot and an exact manifest with database hash, event
count, schema checksum and ledger head. Restore refuses an existing target and
never replaces an active database. The operator procedure is in
`docs/operations/sqlite-reservation-recovery.md`.
