# US equity data sources under QIE's EUR 0 monthly budget

Status: research recommendation, not a provider migration or a strategy certification. Checked 2026-12-03 against provider documentation and QIE's GET-only Alpaca Paper observations.

Update 2026-12-04: Alpaca's [Paper Trading documentation](https://docs.alpaca.markets/us/docs/paper-trading) says a **Paper Only** account is entitled to receive and use only IEX market data, while the [Market Data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) says historical SIP queries with an `end` at least 15 minutes old work without a subscription. QIE's paper credentials returned HTTP 200 for older SIP bars, but an endpoint response does not establish contractual entitlement for this account or permission to redistribute/display SIP. ADR-014/019 and QIE-004/036 must resolve the account type and applicable terms before SIP is incorporated into certified datasets or the panel.

## The actual gap

Alpaca Basic provides real-time IEX data, one exchange, and historical SIP after a 15-minute delay. In QIE's one short 2026-12-03 window, IEX volume was 1.01%–6.20% of SIP volume for SPY, AAPL, MSFT, NVDA and QQQ. This does not estimate a long-run coverage percentage, but is enough to prohibit calling IEX volume or IEX VWAP consolidated US market volume/VWAP. Recent IEX REST bars did respond; first completed-bar availability and the collector's zero-observation cause remain unverified. See [the measured audit](iex-sip-free-feed-audit-2026-12-03.md).

Bars also omit the quote path and queue/latency effects required to certify execution quality. Alpaca says Paper Only accounts receive IEX data and its simulator does not model latency slippage, queue position or market impact. Paper fills alone cannot establish live execution quality.

## Source matrix

| Source | Zero-cost capability verified in provider docs | Role in QIE | Limitation |
| --- | --- | --- | --- |
| Alpaca Basic IEX | Real-time US equity data from IEX; 30 WebSocket symbols; historical REST. | Candidate information set for actual research/paper decisions, subject to availability and signal tests. | One exchange; cannot be labeled consolidated volume/VWAP or NBBO. |
| Alpaca delayed SIP | Historical consolidated data at least 15 minutes old; GET access observed on QIE's account. | Reference tape for post-hoc coverage, feature disagreement and point-in-time research after availability. | Cannot be injected into a decision made before the delay expires. |
| Massive Stocks Basic | USD 0, two years of stock history, minute aggregates and reference/corporate actions, five REST calls/minute; current trading day unavailable until after midnight ET. | Independent next-day historical and corporate-action cross-check, after license review. | Not a same-day live signal or execution feed; no free trades, quotes or WebSockets. |
| Alpha Vantage free | Most datasets at 25 calls/day. | Optional sparse historical cross-check if data entitlements and adjusted/raw fields suit the experiment. | Real-time and 15-minute delayed US market data are premium-only; insufficient as QIE's live feed. |
| IBKR free US stock stream | Cboe One plus IEX, explicitly non-consolidated. | No current migration case while Alpaca is the chosen paper broker. | More venues than IEX alone, but still not the full tape; API entitlements vary. |
| Alpaca Algo Trader Plus | Full real-time US exchange coverage in provider table. | Only a later budget decision if free information proves inadequate for a promising strategy. | USD 99/month, outside the owner's EUR 0/month budget. |

Provider sources: [Alpaca Market Data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq), [Alpaca plan comparison](https://docs.alpaca.markets/us/docs/about-market-data-api), [Alpaca Paper limitations](https://docs.alpaca.markets/us/docs/paper-trading), [Massive pricing](https://massive.com/pricing), [Massive Basic recency](https://massive.com/knowledge-base/article/on-the-free-basic-plan-when-can-i-pull-the-previous-trading-days-data), [Alpha Vantage free and real-time FAQ](https://www.alphavantage.co/support/api-key/), [IBKR market data pricing](https://cdcdyn.interactivebrokers.com/en/pricing/market-data-pricing.php?menu=B). Massive individual market-data terms restrict sharing; review entitlement before any external dashboard display: [Massive terms](https://massive.com/legal/market-data-terms-of-service).

## Recommended sequence

1. Keep Alpaca as broker and current live data candidate. Do not describe IEX-derived volume/VWAP as consolidated.
2. Measure several regular sessions of IEX versus delayed SIP: bar completeness, first availability, OHLC/VWAP/volume disagreement, spread/quote quality where entitled, and resulting ORB/VWAP/Mean Reversion signal disagreement. Persist source, feed, event time and `available_at` for each input.
3. Use delayed SIP only after its availability time in replay. A strategy that relies on SIP information unavailable at the decision time must be rejected or delayed; no lookahead workaround.
4. Evaluate Massive Basic as an independent next-day cross-check of historical bars, corporate actions and universe data. Do not wire it into a live decision path or public panel before entitlement and account-access checks.
5. If IEX-only signals cannot clear QIE's preregistered out-of-sample and paper gates, abstain. A full real-time consolidated feed requires a new budget decision; changing providers without the relevant entitlement does not solve the information gap.

No additional API keys, paid plans or broker changes are authorized by this document. No strategy is considered profitable on this evidence.
