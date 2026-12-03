# QIE historical-bar availability evidence v1

This contract is retained as a historical specification. New evidence uses
`qie.availability-evidence.v2` as specified in
`availability-evidence-v2.md`; legacy v1 SQLite observations remain readable
and may be incorporated into a new v2 artifact. Existing v1 JSON artifacts
are not silently relabeled as v2.

A historical bar is never assumed to have been usable at its event timestamp.
QIE records bounded polling observations containing the 5-minute bar start,
polling start, last response where the bar was absent, first response where it
was present, and hashes of the request and both responses.

The preregistered technical minimum is 100 unique observations across at least
five distinct sessions for **each** included symbol. Every absent-to-present poll gap must be no more than
10 seconds. The point-in-time delay is the ceiling of the maximum observed
delay plus a five-second safety margin, capped by the 900-second dataset-model
limit. Smaller samples remain `INSUFFICIENT_EVIDENCE` and produce a dataset
model with `empirically_verified=false` and no evidence hash.

A certification dataset with multiple symbols requires this minimum for every
requested symbol. Observations of SPY alone cannot certify the availability
assumption for AAPL, MSFT, NVDA or QQQ. The local automated collector probes
all five symbols concurrently at each selected five-minute event. It persists
each successful observation separately and pauses a symbol after three
consecutive failures in a session. The research panel reports counts per
symbol; aggregate counts never imply readiness for an under-sampled symbol.

Evidence is persisted atomically as canonical JSON named by its SHA-256 hash.
Loading recomputes the complete observation set and rejects content or filename
tampering before an availability model can be built.

Passing this check only supports the data-availability assumption. It says
nothing about strategy profitability, does not create `QUANT_GATE_PASS`, and
does not authorize paper or live trading. Changes to the thresholds require a
new schema/version and must not rewrite earlier evidence.
