# QIE market clock and stream contract v1

QIE does not infer exchange holidays from weekdays. It consumes a versioned,
hash-bound XNYS session schedule and validates timezone-aware open and close
times in New York wall time, including the explicit post-2007 US DST rule and
declared early closes. Dates before 2007 fail closed.

Research is restricted to regular hours. A missing session is unknown/closed,
not an invitation to guess. A later adapter may obtain the schedule from a
maintained open-source exchange calendar; its version and source hash must be
persisted with every snapshot.

The initial stream contract accepts only the owner-approved IEX feed and at
most 25 selected symbols. It fails closed on future, stale, reordered,
duplicated, wrong-feed or out-of-universe events. It does not open a broker
connection and it carries no Alpaca credentials.
