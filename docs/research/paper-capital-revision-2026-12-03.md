# Paper capital revision: decision analysis

Status: owner selected EUR 1,000 simulated paper capital and EUR 750 per symbol; Central Brain ADR-012 formal approval is pending. QIE remains `RESEARCH_ONLY` and paper remains gated. No live capital is assumed.

The owner asked to raise both the per-symbol cap and total capital after the initial EUR 200 / EUR 50 policy prevented one-share entries in the five current symbols. This document evaluates a *simulated* Alpaca Paper reference ledger; it does not represent a deposit, a live account balance, or permission to place an order.

## Alternatives

| Policy | Paper capital | Symbol cap | Symbol share | Result for the observed five |
| --- | ---: | ---: | ---: | --- |
| ADR-009 current | EUR 200 | EUR 50 | 25% | None affordable as one whole share. |
| ADR-010 initial proposal | EUR 200 | EUR 100 | 50% | Still none affordable as one whole share. |
| Owner-selected revision | EUR 1,000 | EUR 750 | 75% | One-share entry generally possible at the observed prices, but a single position may consume most of the ledger. |
| Alternative considered | EUR 3,000 | EUR 750 | 25% | One-share entry generally possible at the observed prices while retaining the existing concentration percentage. |

The one-share prices are time dependent. The 2026-12-03 observations were approximately EUR 136 NVDA, EUR 319 AAPL, EUR 429 MSFT, EUR 615 QQQ, and EUR 677 SPY using the recorded ECB USD-to-EUR conversion. Eligibility must be recalculated from fresh prices, FX, buying power, spread, stop distance and data quality before each recommendation. This table is not an entry signal or evidence of positive expectancy.

## Owner-selected limits for EUR 1,000 paper

The original monetary risk limits are multiplied by five to retain their percentages. The symbol ceiling rises to 75% and the sector ceiling to 80%; these are explicitly higher concentrations than the original policy.

| Limit | Current | Proposed paper reference |
| --- | ---: | ---: |
| Per trade risk | EUR 1 | EUR 5 (0.5%) |
| Open risk | EUR 2 | EUR 10 (1%) |
| Daily loss stop | EUR 3 | EUR 15 (1.5%) |
| Weekly loss stop | EUR 6 | EUR 30 (3%) |
| Drawdown pause | EUR 10 | EUR 50 (5%) |
| Hard stop | EUR 20 | EUR 100 (10%) |
| Gross notional | EUR 160 | EUR 800 (80%) |
| Symbol notional | EUR 50 | EUR 750 (75%) |
| Sector notional | EUR 100 | EUR 800 (80%) |
| Concurrent positions | 4 | 4 |

The revision preserves long-only, regular hours, exactly one-share day limit brackets, individual owner permits, zero paid data budget and all quantitative and operational gates. It does not increase live authorization. Paper performance at EUR 1,000 cannot be presented as achievable with a EUR 200 live account.

## Implementation impact after an exact owner decision

The limits are independently enforced in `qie-research/policy.py`, `qie-paper/risk_ledger.py`, `qie-paper/reservations.py`, `qie-paper/recommendation.py`, `qie-paper/oms.py`, and shown by `qie-paper/runtime.py`. The policy schema and ADR-0003/0004 need versioning. The existing paper ledger has no order settlements; migration still needs an explicit compatibility check and fail-closed handling for mismatched policy versions. Tests must check one-share affordability for all five symbols, risk and exposure rejections, EUR conversion, and no order release while gates fail. No individual constant should change in isolation.

ADR-010 (EUR 200/100) and ADR-011 (EUR 3,000/750) are obsolete proposals; ADR-012 records the owner's selection. The staged code keeps the owner authorization gate closed until Central Brain records ADR-012 as approved. Do not treat this document or a passing unit test as an order authorization.
