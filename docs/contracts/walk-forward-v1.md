# QIE walk-forward protocol v1

The protocol freezes chronological train, purge, validation, embargo and test
windows before strategy results are evaluated. The final holdout is excluded
from every development fold and carries its own immutable hash.

Default research geometry:

- 252 training sessions;
- 5 purge sessions;
- 63 validation sessions;
- 5 embargo sessions;
- 63 test sessions;
- 63-session step;
- 126-session final holdout;
- expanding training window;
- familywise alpha 0.05 across at most 20 predeclared hypotheses, producing a
  Bonferroni per-hypothesis alpha of 0.0025.

These are protocol defaults, not evidence that the sample is adequate. Label
horizons, dependence and effective sample size may require a larger purge,
embargo, dataset or holdout. Changing the geometry after seeing results creates
a new experiment family and cannot reuse the old untouched holdout claim.

The module only constructs and validates folds. Strategy promotion still
requires net OOS expectancy, uncertainty intervals, stressed costs, stable
parameters, multiple-testing records and independent paper evidence.
