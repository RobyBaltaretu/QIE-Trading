# QIE first paper readiness

Snapshot date: 2026-12-02

Update 2026-12-03: the owner selected EUR 1,000 simulated paper capital and
EUR 750 per symbol. The v2 limits are staged in code, but Central Brain
ADR-012 remains PROPOSED and the operator owner-authorization gate is closed.
The hard limits below describe the historical ADR-009 authorization; do not
release a paper order until ADR-012 is formally approved and this runbook is
revalidated against the deployed runtime.

Overall status: `BLOCKED`, fail closed. No real broker request or order was
made while producing this snapshot.

## Component status

| Component | Status | Evidence or blocker |
|---|---|---|
| Paper configuration | BLOCKED | Safe defaults are implemented; network and paper mode remain disabled. |
| Credentials | VERIFIED_READ_ONLY | Paper credentials are installed in the local DPAPI store and read-only account/asset/clock/orders/positions validation passed; secrets are not in the repository or Brain. |
| Operational data inputs | PARTIAL_EVIDENCE | Real Alpaca XNYS calendar and ECB USD/EUR artifacts exist. Universe/catalyst evidence and prospective availability observations remain pending. |
| Historical dataset | RESEARCH_ONLY | A real six-page AAPL/SPY IEX bundle (10,571 bars) is integrity-verified, but is not certification eligible until empirical availability evidence is verified. |
| Stream health | OBSERVED_HEALTHY | Authenticated real AAPL IEX observation completed with HEALTHY status and zero open gaps; readiness remains false outside an active stream run. |
| Strategy certification | PENDING_EVIDENCE | Backtest, walk-forward, bootstrap and certification gates exist; no strategy has `QUANT_GATE_PASS` on real frozen data. |
| Recommendation | PENDING_EVIDENCE | Hash-bound `NO_TRADE`/release contract exists; it needs a certified real candidate. |
| Risk reservation | READY_MECHANICALLY | SQLite/WAL, exact release/intent binding and EUR limits pass tests. |
| Broker preflight | PARTIAL_EVIDENCE | Five allowlisted GET parsers and real account validation exist; final preflight remains blocked by dataset, quant gate and active-stream requirements. |
| OMS and reconciliation | READY_MECHANICALLY | Idempotent intent, unknown-submit recovery, nested bracket verification, group-bound exit legs and entry/exit fill handling pass tests. |
| Observability/performance | READY_MECHANICALLY | Append-only hash chains and the 60-session counter pass tests. |
| Owner paper authorization | APPROVED_CONDITIONALLY | Central Brain ADR-009 is approved v2. Each future recommendation still needs its exact short-lived permit. |

`READY_MECHANICALLY` means unit and shadow integration behavior is verified. It
does not mean broker connectivity, quantitative quality or financial readiness.

## Current architecture

```text
Alpaca IEX REST/WebSocket
  -> allowlisted acquisition
  -> raw page bundle + hashes
  -> point-in-time normalization + availability model
  -> feature engine + regime detector
  -> ORB / VWAP Pullback / Mean Reversion
  -> backtest + realistic costs + walk-forward + bootstrap
  -> certification gate: pass, reject or insufficient evidence
  -> traceable recommendation or NO_TRADE
  -> EUR sizing + risk decision
  -> durable SQLite/WAL risk reservation
  -> owner permit for the exact recommendation
  -> live paper-account preflight
  -> idempotent Alpaca paper OMS
  -> reconciliation, audit chain and paper performance registry
```

Local SQLite/WAL is the approved first deployment. Broker credentials are kept
outside the repository in a Windows user-scoped DPAPI store; a secret-injected
environment can be consumed once to populate it without command-line values.
The live Alpaca host is forbidden. KOGNIT and Ballenas are outside the
architecture and are not modified or integrated.

Readiness is derived from a hash-chained local evidence registry. The console
checks artifact bytes and evidence expiry on every status refresh; operator
flags are no longer hard-coded placeholders.

## Historical ADR-009 limits at the 2026-12-02 snapshot

- Internal capital ledger: EUR 200.
- Long only, regular market hours, one whole share.
- Day limit bracket with stop and take profit.
- EUR 1 maximum risk per trade.
- EUR 2 maximum aggregate open risk.
- EUR 50 maximum exposure per symbol.
- EUR 160 maximum gross exposure.
- EUR 3 daily loss stop; EUR 6 weekly loss stop.
- EUR 10 drawdown pause; EUR 20 hard research stop.
- Alpaca Paper only. Live remains forbidden.

## Required sequence before the first paper order

1. Install paper credentials in local environment without placing them in chat,
   Git, logs or Central Brain.
2. Run read-only account, asset, clock, orders and positions validation.
3. Capture real IEX datasets and empirically validate the bar-availability model.
4. Execute the preregistered research protocol and either certify or reject each
   MVP strategy. No pass may be inferred from synthetic tests.
5. Confirm that the conditional ADR-009 authorization remains applicable and
   that the readiness snapshot has no unresolved safety or evidence blocker.
6. Generate a fresh real recommendation. If it is `NO_TRADE`, abstain.
7. For a releasable recommendation, provide the exact short-lived phrase shown
   by QIE. Run preflight again immediately before POST.

After the first paper order, accumulate at least 60 distinct paper sessions and
compare preregistered expected net R with realized net R. This is a paper review
gate, not permission for live trading.
