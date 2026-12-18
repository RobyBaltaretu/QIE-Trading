#!/usr/bin/env python3
"""E01 audit script: holding horizon and entry semantics of the QIE replay pipeline.

Builds a synthetic certification-eligible dataset (no network, no repo changes),
runs qie-research/replay_pipeline.generate and records every simulate_trade call
through a proxy module. The second replay uses the paper flat-by deadline
computed from the same synthetic session close. This checks horizon parity;
the actual paper flattening supervisor belongs to A4.

Run: python3 -I docs/audit/multidisciplinary/scripts/E01_replay_horizon.py
"""
import datetime
import importlib.util
import os
import types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e01_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = {n: load("qie-research", n) for n in (
    "replay_pipeline", "alpaca_dataset", "alpaca_adapter", "features", "point_in_time",
    "regime", "strategies", "backtest", "bootstrap", "quant_metrics")}
OMS = load("qie-paper", "oms")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 11, 30, 14, 30, tzinfo=UTC)
N = 30  # 150-minute synthetic session


def scenario(kind):
    """Returns TEST closes/highs/lows/opens/volumes for one session."""
    rows = []
    # opening range: bars 0-2, high 10.05, low 9.95 -> midpoint 10.00
    rng = [("10.00", "10.05", "9.95", "10.00"), ("10.00", "10.03", "9.97", "10.01"),
           ("10.01", "10.04", "9.98", "10.02")]
    for o, h, l, c in rng:
        rows.append((o, h, l, c, "10000"))
    rows.append(("10.02", "10.09", "10.02", "10.08", "20000"))  # bar 3: breakout close 10.08
    price = 10.08
    for i in range(4, N):
        if kind == "pullback_then_trend":
            if i == 4:
                o, c = 10.08, 10.07
            elif i == 5:
                o, c = 10.07, 10.08  # bar t+2 opens <= limit 10.08 -> fill
            else:
                o, c = price, price + 0.02  # steady trend afterwards
        else:  # "runaway": never comes back to the limit
            o, c = price, price + 0.02
        h, l = max(o, c) + 0.005, min(o, c) - 0.005
        rows.append(("%.3f" % o, "%.3f" % h, "%.3f" % l, "%.3f" % c, "12000"))
        price = c
    if kind.endswith("_wide"):
        rows[0] = ("10.00", "10.05", "9.20", "10.00", "10000")
    return rows


def dataset(kind):
    raw = []
    for i in range(N):
        t = START + datetime.timedelta(minutes=5 * i)
        p = 100 + i * 0.01
        raw.append(R["alpaca_adapter"].RawAlpacaBar("SPY", t, "%.3f" % p, "%.3f" % (p + 0.02),
                                                     "%.3f" % (p - 0.02), "%.3f" % (p + 0.005),
                                                     "100000", 1000, "%.3f" % p))
    for i, (o, h, l, c, v) in enumerate(scenario(kind)):
        t = START + datetime.timedelta(minutes=5 * i)
        raw.append(R["alpaca_adapter"].RawAlpacaBar("TEST", t, o, h, l, c, v, 100, c))
    page = R["alpaca_adapter"].ParsedBarsPage(R["alpaca_adapter"].ADAPTER_VERSION, "a" * 64,
                                              datetime.datetime(2026, 11, 30, 22, tzinfo=UTC),
                                              "b" * 64, tuple(raw), None)
    model = R["alpaca_dataset"].AvailabilityModel("qie.bar-end-delay.v1", 1,
                                                  "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "c" * 64)
    return R["alpaca_dataset"].build_dataset((page,), model, (), datetime.datetime(2026, 12, 1, tzinfo=UTC))


def run(kind):
    calls = []
    bt = R["backtest"]
    proxy = types.SimpleNamespace(**{k: getattr(bt, k) for k in dir(bt) if not k.startswith("__")})

    def recording(plan, replay, costs, assumptions):
        result = bt.simulate_trade(plan, replay, costs, assumptions)
        paper_deadline = OMS.flat_by(START + datetime.timedelta(minutes=5 * N))
        held = bt.simulate_trade(plan._replace(flat_by=paper_deadline), replay, costs, assumptions)
        calls.append((plan, result, held))
        return result
    proxy.simulate_trade = recording
    modules = dict(R)
    modules["backtest"] = proxy
    sessions = {"2026-11-30": (START, START + datetime.timedelta(minutes=5 * N))}
    out = R["replay_pipeline"].generate(
        dataset(kind),
        (R["replay_pipeline"].UniverseMetric("TEST", "50000000", "5", "d" * 64, START),),
        (R["replay_pipeline"].CatalystEvidence("TEST", "2026-11-30", "NONE", START, "e" * 64),),
        "SPY", modules, sessions)
    print("=== scenario:", kind)
    for series in out.base_series:
        print("  %-24s outcomes=%d" % (series.strategy_id, len(series.outcomes)),
              [o.net_r for o in series.outcomes])
    print("  no_trade_counts:", out.no_trade_counts)
    print("  ORB:", out.execution_metrics[0], out.executions[0]["reason"])
    for plan, res, held in calls:
        if plan.signal_id and res is not None:
            hm = lambda t: t.astimezone(UTC).strftime("%H:%M:%S") if t else None
            print("  signal decision=%s entry_valid_until=%s flat_by=%s limit=%s stop=%s target=%s" % (
                hm(plan.decision_at), hm(plan.entry_valid_until), hm(plan.flat_by), plan.entry_limit, plan.stop_price, plan.target_price))
            print("    PIPELINE  : outcome=%s reason=%s entry_at=%s exit_at=%s entry=%s exit=%s bars=%s net_R=%s" % (
                res.outcome.value, res.reason.value, hm(res.entry_at), hm(res.exit_at), res.entry_reference,
                res.exit_reference, res.bars_evaluated,
                None if res.net_r_multiple is None else round(res.net_r_multiple, 3)))
            print("    OMS-DEADLINE: outcome=%s reason=%s exit_at=%s exit=%s bars=%s net_R=%s" % (
                held.outcome.value, held.reason.value, hm(held.exit_at), held.exit_reference,
                held.bars_evaluated, None if held.net_r_multiple is None else round(held.net_r_multiple, 3)))


if __name__ == "__main__":
    run("pullback_then_trend")
    run("runaway")
    run("runaway_wide")
