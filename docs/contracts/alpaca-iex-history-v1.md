# QIE Alpaca IEX history adapter v1

This pure adapter builds and parses Alpaca historical stock-bar requests. It is
locked to the free-policy envelope: at most 25 symbols, five-minute bars, IEX,
raw prices, ascending order and the fixed Alpaca market-data host. It never
accepts or stores credentials and does not perform network calls.

Responses are parsed from the original bytes and retain request and response
SHA-256 hashes. Unrequested symbols, future/reordered/duplicate timestamps,
invalid OHLC geometry and malformed pagination fail closed.

Alpaca bars provide an event timestamp but do not prove when each historical
bar first became available to a past decision. Therefore this adapter emits
raw provider bars only. A later ingestion job must preregister and record its
availability-latency model before converting them to QIE point-in-time bars.
That model is an assumption to stress, not a fact supplied by Alpaca.
