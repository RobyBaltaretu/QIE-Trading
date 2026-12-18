"""Necessary conditions for the E03 binary control. No market data or trading."""
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import datetime
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import E03_common as c


def survival(count, limit, win=148, loss=102):
    """Integer path weights for p=23/50, drawdowns in hundredths of R."""
    mass = {0: 1}
    for _ in range(count):
        nxt = defaultdict(int)
        for drawdown, weight in mass.items():
            nxt[max(0, drawdown - win)] += weight * 23
            if drawdown + loss <= limit:
                nxt[drawdown + loss] += weight * 27
        mass = nxt
    return Decimal(sum(mass.values())) / Decimal(50**count)


def capacity(count):
    validation = c.M["validation"]
    spec = c.M["certification"].DEFAULT_SPEC
    plan = validation.build_walk_forward_plan(
        c.trading_sessions(count), validation.DEFAULT_SPEC,
        datetime.datetime(2030, 1, 1, tzinfo=c.UTC))
    days = [d for f in plan.folds for d in f.test]
    if len(set(days)) != len(days) or set(days).intersection(plan.holdout):
        raise ValueError("OOS windows overlap")
    required = spec.minimum_effective_trades
    return dict(total=count, folds=len(plan.folds), oos=len(days),
                minimum_fills=required, shortfall=max(0, required-len(days)))


def report():
    spec = c.M["certification"].DEFAULT_SPEC
    dd = Decimal(spec.maximum_drawdown_r)*100
    if dd != int(dd):
        raise ValueError("unsupported drawdown precision")
    upper = survival(spec.minimum_effective_trades, int(dd))
    return dict(scenarios=[capacity(n) for n in (640, 765, 766)],
                binary_edge_r="0.15", win_probability="0.46", cost_r="0.04",
                stressed_drawdown_limit_r=spec.maximum_drawdown_r,
                binary_population_pf=str(Decimal(23*150)/Decimal(27*100)),
                stressed_population_pf=str(Decimal(23*148)/Decimal(27*102)),
                required_pf=spec.minimum_profit_factor,
                max_acceptance_at_640="0" if capacity(640)["shortfall"] else str(upper),
                stressed_dd_survival_at_minimum_fills=str(upper),
                target="0.80", status="INFEASIBLE" if upper < Decimal("0.8") else "UNDETERMINED")


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
