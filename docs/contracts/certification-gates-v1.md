# QIE quantitative certification gates v1

The gate evaluator deliberately avoids the word "profitable". Its strongest
result is `QUANT_GATE_PASS`, which still sets `paper_authorized=false` and
`live_authorized=false`.

Default structural gates require:

- immutable protocol, data, code and configuration hashes;
- a predeclared hypothesis index and adjusted alpha no greater than 0.0025;
- every walk-forward fold and the one-time holdout to have positive net
  expectancy and a confidence-interval lower bound above zero;
- profit factor at least 1.3 in every required fold;
- effective sample size of at least 300 trades across evaluated folds;
- maximum drawdown no greater than 10 R;
- stressed-cost and parameter-stability gates to pass;
- negative experiments to be registered;
- exactly one holdout evaluation.

Failing quantitative performance produces `REJECT`. Missing sample size,
holdout or governance evidence produces `INSUFFICIENT_EVIDENCE`. Reusing the
holdout produces `REJECT`.

The unit tests use synthetic metrics only to verify gate behavior. They are not
financial evidence for ORB, VWAP Pullback, Mean Reversion or any other strategy.
Real evidence must come from frozen point-in-time datasets and the approved
walk-forward protocol, followed later by independently authorized paper gates.
