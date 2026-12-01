# QIE session block bootstrap v1

Time Machine v2 resamples contiguous blocks of historical session outcomes so
short-range dependence is not destroyed by independent bar draws. Cases are
selected explicitly by strategy version and preregistered regime, must be
available at the analysis timestamp, and carry immutable evidence hashes.

The default baseline requires at least 30 similar cases, uses blocks of five
sessions, 5,000 deterministic resamples with seed 19, a 95% interval and an
extra 0.05 R cost stress. These controls are versioned hypotheses, not evidence
that the defaults are optimal.

The result reports the observed and stressed mean, percentile interval and the
fraction of bootstrap means above zero. It is an uncertainty diagnostic, not a
forecast, probability of winning or substitute for walk-forward/holdout
certification. Synthetic unit-test results are not financial results.
