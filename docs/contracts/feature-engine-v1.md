# QIE Feature Engine contract v1

The core feature vector is a deterministic projection of the latest 21
validated five-minute raw bars available at decision time. It includes
one-bar return, distance from SMA20, realized volatility, ATR14, distance from
20-bar VWAP and relative volume.

Every vector binds the market snapshot ID, complete bars hash, exact input
prefix hash, feature-set version and decision timestamp. Future data,
insufficient history, non-five-minute input and hash tampering fail closed.

These are technical measurements, not signals and not evidence of positive
expectancy. Corporate-action, calendar and data-quality validation remains an
upstream obligation of the point-in-time snapshot contract.
