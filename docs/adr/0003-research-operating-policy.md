# ADR-0003: Research operating policy

- Status: Accepted
- Accepted: 2026-12-01
- Mode: RESEARCH_ONLY
- Central Brain decisions: ADR-001, ADR-002, ADR-003, ADR-004, ADR-005, ADR-007

## Decision

The definitive project name is Quant Intelligence Engine (QIE). External paid
market-data and AI-service budget is EUR 0 per month. Local computation and
free/open sources are allowed, subject to their licenses and quality limits.

Research and future paper capital is EUR 200. Monetary limits use euro cents:

| Limit | Value |
|---|---:|
| Risk per trade | EUR 1 |
| Aggregate open risk | EUR 2 |
| Daily loss stop | EUR 3 |
| Weekly loss stop | EUR 6 |
| Drawdown pause and review | EUR 10 |
| Hard research stop | EUR 20 |
| Gross notional | 80% of capital |
| Single symbol | 25% of capital |
| Single sector | 50% of capital |
| Open positions | 4 maximum |

Short selling, leverage, margin, overnight holdings and live endpoints are not
authorized. USD instruments require a point-in-time EUR/USD conversion with
source provenance; no constant exchange rate may be assumed.

The initial universe is selected before each session from at most 25 active,
tradable US-listed stocks or ETFs (fractionability amended by ADR-0007). It is long-only and regular
hours only. Candidates require price at least USD 5, at least 60 sessions of
history, 20-day median dollar volume of at least USD 20 million and median
spread no greater than 20 basis points. OTC, penny, leveraged/inverse and
corporate-action-ambiguous instruments are excluded.

Alpaca is the future paper-broker candidate, not an approved live broker.
Local research implementation is authorized. Paper requires separate gates and
live remains NO-GO.

The executable policy is `qie-research/policy.py`. Any relaxation requires a
new owner-approved decision and a versioned policy schema.
