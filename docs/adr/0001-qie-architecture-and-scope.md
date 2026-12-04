# ADR-0001: QIE architecture, scope, and safety boundaries

- Status: Proposed
- Date: 2026-11-30
- Brain task: QIE-003
- Mode: RESEARCH_ONLY
- Live trading: disabled; NO-GO by default

## Deployment boundary decision

Owner approval on 2026-12-01 fixes QIE as an independent project. It is not a
module of KOGNIT or Ballenas, shares no runtime state, database, credentials, or
broker integration with them, and neither project is a planned consumer of QIE.

The initial deployment is local. A future VPS migration must preserve the
versioned contracts and isolation boundary; it is a deployment change, not an
authorization for paper or live trading.

## Context

The upstream repository is a useful collection of small trading tools, but its
local JSON workflow, procedural broker permissions, simplified replay, and
unofficial market-data dependencies are not an execution-grade foundation.
QIE therefore reuses concepts and verified fixtures, not the current broker or
Time Machine path as its production core.

## Decision

QIE is organized as a modular monolith until measured scale or ownership needs
justify another deployment boundary. Interfaces are versioned Python contracts;
they do not imply one microservice per module.

The logical flow is:

1. Market Data Engine and exchange clock/calendar
2. Feature Engine and asynchronous qualitative analysis
3. Regime Engine
4. Strategy Engine
5. Evidence and Expectancy Engine
6. Portfolio and Sizing
7. mandatory Risk Gateway
8. Recommendation API/UI

An append-only event store, experiment provenance, and observability cross all
components. An OMS is excluded from research and may be added only for an
explicitly approved paper phase.

## Runtime modes

| Mode | Allowed | Forbidden |
|---|---|---|
| research | immutable datasets, replay, experiments, recommendations marked research | broker credentials, order submission |
| paper | approved recommendation flow, paper OMS, reconciliation | live credentials and live endpoints |
| live | none until independent certification and explicit owner approval | enabled by default, implicit fallback from paper |

Credentials, storage, configuration, and deployment identity are separate per
mode. A mode cannot be selected by an LLM-authored payload.

## Mandatory invariants

A recommendation is `NO_TRADE` unless all relevant invariants hold:

- exchange session and strategy window are known and valid, even when optional
  before/after configuration values are absent;
- input range and required bars are complete, unique, ordered, in-session, and
  available as of the decision time;
- the signal is unexpired, compatible with the detected regime, and has not
  already crossed its stop, target, or invalidation boundary;
- the execution reference is a fresh executable bid/ask or explicitly approved
  equivalent observed after the signal decision, never a silent stale fallback;
- aggregate realized, unrealized, reserved, and unknown risk is reconciled;
  unknown risk blocks exposure increases;
- evidence and costs are versioned, reproducible, and meet the strategy's
  predeclared research gate;
- the Risk Gateway is fail-closed and cannot be bypassed by the LLM, UI, or OMS.

For any future paper order, authorization must bind the canonical order intent,
account snapshot, data snapshot, user identity, nonce, issue time, and expiry.
It is one-use and atomically revalidated immediately before submission.

## Core contracts

- `MarketEvent`: symbol, venue/source, event/receive time, sequence, bid/ask,
  OHLCV, quality flags.
- `FeatureSnapshot`: as-of time, feature-set version, values, missingness and
  provenance.
- `Signal`: strategy/version, symbol, side, decision time, entry range, expiry,
  invalidation and required regime.
- `Evidence`: model/experiment version, OOS period, sample/effective N, expected
  net R and interval, costs, regime and provenance.
- `Recommendation`: signal, evidence, sizing, risk verdict, status, reasons and
  expiry.
- `OrderIntent` and `Fill`: paper/future only; never accepted from free-form LLM
  text.

All timestamps are UTC internally. Exchange calendars define session semantics.
Every artifact is tied to a `run_id` and immutable code/data/config versions.

## Threat model

Primary hazards include stale or future data, incomplete bars, clock drift,
provider degradation, prompt injection, approval replay, TOCTOU between risk and
submission, duplicate/out-of-order fills, ambiguous timeouts, partial fills,
crash between state updates, orphan protective orders, and unreported broker
state.

Controls include schema validation, quality gates, short-lived one-use
authorizations, atomic reservations, idempotency keys, an append-only ledger,
broker-authoritative reconciliation, kill switches, least-privilege credentials,
and deterministic code in the critical path.

## Quantitative certification boundary

No strategy is called profitable from unit tests, Monte Carlo path count, a
single symbol, or an external example. Promotion requires a frozen temporal
protocol, point-in-time universe, executable post-decision prices, realistic
costs, multiple-testing control, untouched holdout, stressed results, stable
parameters, and paper evidence. Failure archives or rejects the strategy rather
than retuning on the holdout.

## Consequences

- Las piezas `trader-*` restantes son legado de investigación, no componentes
  instalables de QIE. La ruta heredada de órdenes, su plugin y sus tests fueron
  archivados y deshabilitados en A1; solo se conservan para trazabilidad.
- QIE initially favors clear in-process contracts over distributed complexity.
- Data-provider, broker, capital/risk, and universe choices remain owner
  decisions; this ADR does not silently approve them.
- Live remains unavailable until a later ADR records independent review and
  explicit authorization.
