# ADR-0005: Staged Alpaca Paper capital revision

- Status: Withdrawn. The later written owner policy restores ADR-0003 and ADR-0004; Central Brain ADR-012 remains a historical PROPOSED record and must not be approved or activated.
- Date: 2026-12-03.
- Scope: simulated QIE Alpaca Paper ledger only.
- Replaces the EUR 200 / EUR 50 operational envelope of ADR-0003 and ADR-0004 only after formal approval. ADR-010 and ADR-011 are obsolete proposals.

## Decision selected by owner

Capital EUR 1,000; exactly one whole share per day limit bracket; maximum EUR 750 per symbol (75%), EUR 800 gross (80%) and EUR 800 per sector (80%). Trade risk EUR 5, aggregate open risk EUR 10, daily stop EUR 15, weekly stop EUR 30, drawdown pause EUR 50 and hard stop EUR 100. Maximum four open positions. Long only, regular market hours, no margin, shorts, overnight, live or paid feed.

The 75% symbol cap is deliberate concentration. It allows a single expensive share inside the simulated ledger at the prices observed on 2026-12-03, but it does not make that share a valid trade. A stop wider than EUR 5/share, stale FX/data, poor spread, failed preflight or uncertified strategy must still return NO_TRADE/BLOCK. Live capital and capacity remain unasserted.

## Activation and migration

The EUR 1,000 policy was staged but never formally approved. The current executable policy is EUR 200 and uses `qie.research-policy.v3` and `qie.paper-risk.v3`. The operator owner-authorization flag remains false. No paper order can be released until the quantitative and operational gates pass and the owner gives the separate exact permit for that order.

The risk ledger stores the schema and capital in an atomic marker. An unversioned ledger with risk events is rejected. Runtime rejects migration when OMS, reservation or risk activity exists. The observed local risk, OMS and reservation ledgers contained zero rows before this restoration, so that installation is eligible for an empty-ledger migration on next open. Any nonempty deployment requires explicit reconciliation and migration instead of silent revaluation.

Central Brain approval is a governance event, not an instruction to place an order. Each later paper recommendation still needs its separate exact short-lived permit. QIE remains `RESEARCH_ONLY` and live remains NO-GO.
