# QIE historical-bar availability evidence v1

A historical bar is never assumed to have been usable at its event timestamp.
QIE records bounded polling observations containing the 5-minute bar start,
polling start, last response where the bar was absent, first response where it
was present, and hashes of the request and both responses.

The preregistered technical minimum is 100 unique observations across at least
five distinct sessions. Every absent-to-present poll gap must be no more than
10 seconds. The point-in-time delay is the ceiling of the maximum observed
delay plus a five-second safety margin, capped by the 900-second dataset-model
limit. Smaller samples remain `INSUFFICIENT_EVIDENCE` and produce a dataset
model with `empirically_verified=false` and no evidence hash.

A certification dataset with multiple symbols additionally requires this
minimum for every requested symbol. Observations of SPY alone cannot certify
the availability assumption for AAPL, MSFT, NVDA or QQQ. The local automated
collector initially measures SPY only; other symbols remain research-only
until they have their own bounded evidence.

Evidence is persisted atomically as canonical JSON named by its SHA-256 hash.
Loading recomputes the complete observation set and rejects content or filename
tampering before an availability model can be built.

Passing this check only supports the data-availability assumption. It says
nothing about strategy profitability, does not create `QUANT_GATE_PASS`, and
does not authorize paper or live trading. Changes to the thresholds require a
new schema/version and must not rewrite earlier evidence.
