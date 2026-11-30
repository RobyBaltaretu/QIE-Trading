# ADR-0002: Reservation ledger storage backend

- Status: Proposed - owner decision required
- Date: 2026-11-30
- Brain tasks: QIE-003, QIE-018
- Mode: RESEARCH_ONLY
- Decision made: no

## Context

The risk reservation reference now defines atomic capacity checks, idempotency,
one-use authorization, an append-only hash-linked event stream, deterministic
rebuild, and a backend-neutral `ReservationStore` protocol. It is intentionally
in-memory. That proves process-local behavior but not crash durability,
cross-process isolation, multi-agent coordination, or adversarial authenticity.

Choosing a durable backend changes the operational boundary and requires owner
approval. This ADR records the evidence and gates without silently selecting a
database.

## Options and evidence matrix

| Criterion | SQLite with WAL | PostgreSQL | SQLite development + PostgreSQL shared |
|---|---|---|---|
| Local setup and deterministic tests | Strong; one file and low operational cost | Heavier; service lifecycle is required | Strong locally |
| Concurrent writers across processes | Serialized writes; acceptable only after measured contention tests | Strong transaction and row-locking primitives | Production follows PostgreSQL; local behavior differs |
| Shared/multi-host deployment | Poor fit; network filesystems and copied files add risk | Native client/server fit | Native in shared environments |
| Atomic reservation implementation | `BEGIN IMMEDIATE` plus unique constraints can provide a bounded design | Serializable transaction or explicit locking can provide a bounded design | Two implementations must remain conformant |
| Operational recovery | Simple file backup but restore/WAL handling must be specified | Mature backup, PITR and replication options; more operations | Two recovery procedures |
| Schema migration burden | Low initially | Moderate | Highest; migrations and SQL differences must be tested twice |
| Observability and audit queries | Adequate at small scale | Stronger operational tooling and concurrent analytics | Depends on environment |
| Main risk | Lock contention and accidentally treating a local file as distributed coordination | Operational complexity and configuration errors | Semantic drift between backends |

No throughput, latency, durability, or cost claim in this table is a benchmark.
Those claims require measurements in the intended environment.

## Required semantics for every adapter

An adapter is not acceptable merely because it can store events. It must pass
the reusable reservation-store conformance suite and demonstrate:

1. atomic risk and cash reservation under real concurrent transactions;
2. uniqueness and conflict detection for reservation and authorization IDs;
3. stable idempotency across process restart;
4. one-use authorization and replay rejection across restart;
5. ordered append-only events with verified payload and previous-event hashes;
6. a separately trusted/anchored head, or an explicitly documented weaker
   threat model;
7. deterministic recovery of active totals and terminal states;
8. transaction rollback and fail-closed behavior on timeout, disconnect,
   partial write, migration mismatch, and corrupted state;
9. UTC timestamp and numeric precision rules identical to the reference;
10. backups, restore drills, retention, migrations, and least-privilege access.

The shared tests live in `tests/reservation_store_contract.py`. A durable
adapter must override the restart fixture so the suite closes and reopens the
real database instead of rebuilding an in-memory object directly.

## Decision drivers

The owner should decide after supplying the expected deployment topology:

- single local research process versus multiple concurrent agents/processes;
- whether different machines need shared reservations;
- recovery-point and recovery-time objectives;
- acceptable operational burden and hosting budget;
- expected write rate and retention period;
- whether local and shared environments may use different databases.

## Provisional recommendation, not an approval

If QIE remains one local research process, SQLite/WAL is the smallest durable
candidate to benchmark. If reservations coordinate multiple processes or
machines, PostgreSQL is the safer candidate to validate first. A hybrid design
is justified only if the conformance suite runs against both backends in CI and
the team accepts the additional migration and semantic-drift burden.

## Acceptance gates before implementation is called complete

- owner records the selected topology and backend;
- schema and transaction design receive a threat-model review;
- adapter passes the common contract plus backend-specific fault injection;
- concurrency tests use separate processes and independent connections;
- crash/restart and backup/restore drills preserve replay protection;
- measured evidence is recorded, including failed and stressed cases;
- paper and live modes remain disabled by default and require separate approval.

## Consequences

No durable adapter is implemented by this ADR. The in-memory backend remains an
executable research reference, not a production store. Storage selection and
paper/live authorization remain independent decisions.
