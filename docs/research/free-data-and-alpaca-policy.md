# Free-data and Alpaca policy

- Verified: 2026-12-01
- Budget: EUR 0 per month for external data and AI services
- Broker status: future paper candidate only

## Verified official capabilities

Alpaca documents that paper trading is free and available to paper-only users.
Paper-only accounts receive IEX market data. Paper is a simulation and omits or
simplifies market impact, information leakage, latency slippage, queue position,
price improvement, regulatory fees and dividends. QIE therefore cannot use a
paper result as a substitute for its own cost model or live evidence.

The Basic market-data plan is free. The official plan page currently documents:

- real-time US equities data from IEX rather than consolidated SIP;
- 30 WebSocket equity symbols;
- historical data since 2016;
- a 15-minute restriction on the latest historical window;
- 200 historical API calls per minute.

Alpaca describes IEX as a single exchange and notes that it represents only a
small portion of total US market volume. Any strategy whose edge depends on
consolidated quotes, precise spread, queue position or complete market volume is
not certifiable from IEX alone.

Fractional trading is available for eligible assets in paper and live accounts,
with a documented minimum notional starting at USD 1. Eligibility must be read
from the asset record (`fractionable=true`); it must never be assumed from a
symbol name. Fractional short sales are not supported.

## QIE usage policy

1. Use free historical/delayed data only for reproducible offline research.
2. Record feed (`iex`, delayed/consolidated when legitimately available), plan,
   request time, event time and availability time in every dataset manifest.
3. Cap the streamed research universe at 25 symbols, below the documented free
   limit of 30.
4. Do not silently substitute IEX for SIP or treat their volumes/spreads as
   equivalent.
5. If required coverage is unavailable for zero cost, return `NO_DATA` or
   `NO_TRADE`; do not activate a paid fallback.
6. Store no credentials in Git, prompts, fixtures or logs.
7. Keep Alpaca paper and live hosts/credentials structurally separate. Live
   endpoints remain forbidden.

## Primary sources

- [Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading)
- [Alpaca market-data plans](https://docs.alpaca.markets/us/docs/about-market-data-api)
- [Alpaca market-data FAQ](https://docs.alpaca.markets/us/v1.1/docs/market-data-faq)
- [Alpaca historical stock data](https://docs.alpaca.markets/us/docs/historical-stock-data-1)
- [Alpaca fractional trading](https://docs.alpaca.markets/us/docs/fractional-trading)
- [Alpaca authentication](https://docs.alpaca.markets/us/v1.1/docs/authentication-1)
