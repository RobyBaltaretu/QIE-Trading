# Free IEX versus delayed SIP: preliminary coverage audit

Observation date: 2026-12-03. Mode: GET-only research; no order request.

## What was observed

The configured Alpaca Paper account returned HTTP 200 for `feed=iex` and
`feed=sip` historical 5-minute bars. Both calls used the same raw US equity
window, 2026-12-03 14:30–15:23 UTC, after the last requested bar was more
than 20 minutes old. The page was complete (`next_page_token` absent).

| Symbol | IEX bars | SIP bars | IEX volume / SIP volume |
| --- | ---: | ---: | ---: |
| SPY | 11 | 11 | 2.67% |
| AAPL | 11 | 11 | 4.54% |
| MSFT | 11 | 11 | 6.20% |
| NVDA | 11 | 11 | 2.32% |
| QQQ | 11 | 11 | 1.01% |

Separate IEX GETs for SPY historical windows approximately 5, 10 and 20
minutes old all returned HTTP 200 and a matching bar. This corrects the
earlier assumption that the free plan's 15-minute SIP historical restriction
necessarily prevents near-current IEX historical reads. These checks do not
establish the first availability time of a completed bar.

Alpaca documents IEX as one exchange and SIP as the consolidated tape. Its
free data FAQ says recent SIP queries require a subscription, while older SIP
history is accessible after a 15-minute delay. Paper-only accounts receive
IEX real-time data. Sources: [Alpaca Market Data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq),
[Market Data API](https://docs.alpaca.markets/us/docs/about-market-data-api),
[Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading).

## Implications for QIE

- Treat IEX volume and IEX VWAP as single-exchange measures. The observed
  volume shares make market-wide VWAP or consolidated volume claims invalid.
- Preserve live IEX as a potentially usable real-time input. Use delayed SIP
  only after its documented availability time for comparison, research and
  execution-quality diagnostics. A replay must never expose delayed SIP to a
  decision earlier than the live system could have received it.
- Compare IEX/SIP price levels, bar gaps, volume, VWAP and feature disagreement
  across multiple symbols and sessions. Then rerun ORB, VWAP Pullback and Mean
  Reversion with the same information set available to paper execution.
- Paper fills are simulated and do not establish live slippage or queue
  outcomes. Keep strategy and paper gates blocked until independent evidence
  passes the preregistered tests.

The automatic availability collector had zero observations and entered
`AVAILABILITY_PAUSED` on this date. Its code rejects a bar already present on
the first poll, and the final paused state does not preserve the preceding
error class. This is a plausible cause, not a verified attribution. Record
per-symbol poll outcomes and errors before changing the availability model.

This is one short intraday sample. It cannot certify coverage stability,
strategy expectancy, data licensing beyond the observed account access, or
paper execution quality.
