# QIE experiment registry v1

Every strategy hypothesis is preregistered with immutable protocol, data,
code and configuration hashes plus its multiple-testing index and adjusted
alpha. The local SQLite/WAL registry is append-only at the application layer;
its events form a SHA-256 chain.

Walk-forward fold metrics are recorded by hash before the final holdout. The
holdout can be evaluated once only. A `QUANT_GATE_PASS` cannot be finalized
without that one evaluation, while rejection and insufficient evidence can
always be recorded so negative research is not hidden.

The registry records evidence governance. It neither runs a simulation nor
authorizes paper or live trading. Database backup, verification and restore
must use the approved SQLite recovery procedure.
