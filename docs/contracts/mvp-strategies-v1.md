# QIE MVP strategy baselines v1

The first strategy implementations are deterministic long-only baselines that
emit `CANDIDATE` or `NO_TRADE`. They never emit an order or a profitability
claim. Every signal binds market, feature and regime hashes.

- ORB Long requires the exact first three contiguous five-minute bars, a
  compatible regime, minimum relative volume and a later closed bar above the
  opening-range high. Missing, duplicated, reordered or out-of-session bars
  fail closed without imputation.
- VWAP Pullback Long requires an upward regime, adequate relative volume and a
  closed bar that touches and reclaims cumulative session VWAP.
- Mean Reversion Long requires a sideways regime plus a bullish closed bar at
  least 20 bps below session VWAP. It targets VWAP and places the research stop
  below the observed low by a fraction of ATR.

All thresholds and exits are preregistered baseline hypotheses. They must be
tested with realistic costs, walk-forward folds, an untouched holdout and the
certification gates. Passing unit tests proves mechanics only, not edge.
