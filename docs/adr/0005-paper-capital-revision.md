# ADR-0005: Staged Alpaca Paper capital revision

- Status: Owner selected; Central Brain ADR-012 PROPOSED, formal approval pending.
- Date: 2026-12-03.
- Scope: simulated QIE Alpaca Paper ledger only.
- Replaces the EUR 200 / EUR 50 operational envelope of ADR-0003 and ADR-0004 only after formal approval. ADR-010 and ADR-011 are obsolete proposals.

## Decision selected by owner

Capital EUR 1,000; exactly one whole share per day limit bracket; maximum EUR 750 per symbol (75%), EUR 800 gross (80%) and EUR 800 per sector (80%). Trade risk EUR 5, aggregate open risk EUR 10, daily stop EUR 15, weekly stop EUR 30, drawdown pause EUR 50 and hard stop EUR 100. Maximum four open positions. Long only, regular market hours, no margin, shorts, overnight, live or paid feed.

The 75% symbol cap is deliberate concentration. It allows a single expensive share inside the simulated ledger at the prices observed on 2026-12-03, but it does not make that share a valid trade. A stop wider than EUR 5/share, stale FX/data, poor spread, failed preflight or uncertified strategy must still return NO_TRADE/BLOCK. Live capital and capacity remain unasserted.

## Activation and migration

The v2 research policy and paper component limits are staged in code. The operator owner-authorization flag is false until Central Brain records ADR-012 as APPROVED via its local owner-token CLI; the token must never be shown to an agent or stored in QIE. No paper order can be released under the staged policy before that event and the quantitative/operational gates.

The risk ledger stores `qie.paper-risk.v2` and capital in an atomic policy marker. An unversioned ledger with risk events is rejected. Runtime also rejects an unversioned ledger with OMS or reservation activity. The observed local risk, OMS and reservation ledgers all contained zero rows before the change, so the existing local installation is eligible for an empty-ledger migration on next open. Any nonempty deployment requires explicit reconciliation and migration instead of silent revaluation.

Central Brain approval is a governance event, not an instruction to place an order. Each later paper recommendation still needs its separate exact short-lived permit. QIE remains `RESEARCH_ONLY` and live remains NO-GO.
