# QIE historical-bar availability evidence v2

The collector starts no later than the end of a five-minute bar and polls the
authenticated historical endpoint. Each observation stores the bar identity,
polling start, first response containing that bar, request hash and response
hash. If an earlier poll did not contain the bar, its timestamp and response
hash are also stored. A first-poll presence has both absence fields set to
`null`; QIE never invents an absent response.

The first-present timestamp is a conservative **upper bound** on the bar's
availability, whether or not an absent poll was observed. For an
absent-to-present pair, the polling interval must be at most ten seconds.
For a first-present observation, no absent-to-present interval is asserted.
Both kinds contribute their conservative upper bound to the maximum observed
delay. The model delay is its ceiling plus five seconds and may not exceed
900 seconds.

Certification still requires at least 100 unique observations across at least
five distinct sessions **for each requested symbol**. Smaller samples remain
`INSUFFICIENT_EVIDENCE`; no evidence hash is supplied to a certifiable dataset.
The canonical evidence hash binds the observation type implicitly through its
nullable absence fields and the v2 schema version. The v2 SQLite table leaves
v1 rows untouched and reads both tables when assembling a new v2 evidence
artifact. Duplicate symbol/event identities across tables fail validation.

This is only evidence about historical bar availability. It does not prove
that the IEX feed covers the consolidated US market, that a strategy is
profitable, or that paper orders are allowed.
