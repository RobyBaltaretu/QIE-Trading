# QIE Risk Gateway v2 integration contract

Status: Stage 1 A3 safety integration. `RESEARCH_ONLY` remains mandatory.

`paper_orchestrator.prepare` requires an immutable `RiskSnapshot` and invokes
`gateway.evaluate` before sizing or reserving. Missing snapshots, a mismatched
symbol/side/entry/stop/target/time, and every verdict except `PASS_RESEARCH`
block preparation. The gateway decision and its snapshot hash contribute to
`risk_decision_hash`; `PASS_RESEARCH` is never supplied as a literal. The
intraday quote TTL is 10 seconds. A kill switch produces `BLOCK`; a stale
quote produces `NO_TRADE`. Neither verdict can create a reservation.

The operator's local dry-run reads an integrity-checked IEX quote cache,
verified calendar, stream health, risk ledger and quantitative gate to compose
the snapshot. It currently has **no verified halt/trading-status feed** and
therefore sets `trading_status=UNKNOWN`. This deliberately blocks the
operator path until C2 supplies authenticated statuses and a test proves that
halts are blocked. A synthetic unit fixture may mark a symbol `OPEN`; this
does not authorize an order or prove production readiness.

Remaining controls: A6 prospective loss budgets, A8 signed one-use owner
permit, A9 independent kill switch, C2 halt statuses, C4 transactional
readiness and C5 broker-backed state. The gateway's research verdict is not a
paper capability. No paper POST is permitted by this contract.

Entries require LONG and quote age strictly below 10 seconds. Callers may shorten the TTL only.
