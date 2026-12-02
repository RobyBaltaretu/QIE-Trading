# QIE quantitative orchestrator v1

Status: implemented for immutable session-level backtest outcomes. Real-market
outcomes have not yet been generated.

The operator batch is deliberately all-or-nothing for the three MVP families:
`ORB_LONG_V1`, `VWAP_PULLBACK_LONG_V1` and `MEAN_REVERSION_LONG_V1`.

For each preregistered experiment QIE freezes the walk-forward plan, adjusted
alpha, eligible dataset hash, source-tree hash and quantitative configuration.
It then:

1. selects only each fold's test sessions;
2. requires one aggregated net-R outcome per session;
3. performs deterministic session block bootstrap with extra cost stress;
4. computes stressed expectancy, confidence interval, profit factor and maximum
   drawdown;
5. derives parameter stability from at least two neighboring configurations;
6. records every fold in the immutable experiment registry;
7. rejects failed development folds without looking at the holdout;
8. evaluates the holdout exactly once only after all development folds qualify;
9. records PASS, REJECT or INSUFFICIENT_EVIDENCE, including negative results.

A quantitative pass is not a profitability claim and does not authorize an
order. It only makes that strategy eligible for later recommendation and paper
gates.

The remaining upstream step is to generate the session-level outcome files from
the frozen Alpaca dataset through the shared strategy/backtest path; synthetic
outcomes cannot populate operational readiness.
