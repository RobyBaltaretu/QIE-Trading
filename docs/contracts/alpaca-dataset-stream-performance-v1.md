# QIE Alpaca dataset, stream and paper performance v1

Historical Alpaca pages are frozen with request/response hashes, raw prices,
IEX identity, license label and an explicit bar-availability model. A dataset
is certification-eligible only when that model is marked empirically verified;
an assumed delay remains research-only. Every excluded session records a
bounded reason and evidence hash.

The stream supervisor models connection, authentication, subscription,
heartbeat silence, per-symbol sequence gaps, explicit gap closure and capped
exponential reconnect. Any open gap or silence degrades the stream and blocks
paper preflight.

The paper performance registry records every recommendation, including
`NO_TRADE`, before any outcome. Executed outcomes are immutable and compared
with the preregistered expected net R. Progress reports distinct observed
sessions and the remaining count toward the 60-session paper review. It never
changes strategy parameters automatically.
