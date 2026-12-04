#!/usr/bin/env python3
"""E01 audit script: exact QIE replay pipeline on a synthetic multi-session dataset.

Data: driftless geometric random walk (no edge by construction), 5-minute bars,
U-shaped intraday volume, prices in the USD 10-40 band compatible with whole-share
trading under the EUR 50 per-symbol cap. Nothing is fitted; the purpose is to
measure mechanics: signal frequency, fill rate, exit reasons, holding time and
cost drag in R. Results under a random walk are the null distribution: any
positive mean net R would indicate a simulator bias.

Run: python3 -I docs/audit/multidisciplinary/scripts/E01_synthetic_pipeline.py [sessions] [seed]
"""
import collections
import datetime
import importlib.util
import math
import os
import random
import statistics
import sys
import types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
UTC = datetime.timezone.utc


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e01_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = {n: load("qie-research", n) for n in (
    "replay_pipeline", "alpaca_dataset", "alpaca_adapter", "features", "point_in_time",
    "regime", "strategies", "backtest", "bootstrap", "quant_metrics")}
SYMBOLS = {"AAA": (12.0, 0.0025), "BBB": (25.0, 0.0018), "CCC": (38.0, 0.0012), "DDD": (18.0, 0.0030)}
NBARS = 78


def volume_profile(i):
    return 1 + 2.5 * math.exp(-i / 5.0) + 1.2 * math.exp(-(NBARS - 1 - i) / 5.0)


def build(nsessions, seed):
    rng = random.Random(seed)
    day = datetime.date(2026, 1, 5)
    sessions, raw = {}, []
    prices = {s: p for s, (p, unused) in SYMBOLS.items()}
    prices["SPY"] = 30.0
    while len(sessions) < nsessions:
        if day.weekday() < 5:
            opened = datetime.datetime.combine(day, datetime.time(14, 30), UTC)
            sessions[day.isoformat()] = (opened, opened + datetime.timedelta(minutes=5 * NBARS))
            for sym, (unused, sigma) in list(SYMBOLS.items()) + [("SPY", (0, 0.0008))]:
                p = prices[sym] * math.exp(rng.gauss(0, sigma * 3))  # overnight gap
                for i in range(NBARS):
                    t = opened + datetime.timedelta(minutes=5 * i)
                    s = sigma * (1.6 if i < 6 else 1.0)
                    path = [p]
                    for unused_k in range(5):
                        path.append(path[-1] * math.exp(rng.gauss(0, s / math.sqrt(5))))
                    o, c = path[0], path[-1]
                    h = max(path) * (1 + abs(rng.gauss(0, s / 4)))
                    l = min(path) * (1 - abs(rng.gauss(0, s / 4)))
                    v = int(20000 * volume_profile(i) * math.exp(rng.gauss(0, 0.35)))
                    raw.append(R["alpaca_adapter"].RawAlpacaBar(
                        sym, t, "%.2f" % o, "%.2f" % max(h, o, c), "%.2f" % min(l, o, c), "%.2f" % c,
                        str(v), 100, "%.2f" % c))
                    p = c
                prices[sym] = p
        day += datetime.timedelta(days=1)
    # alpaca prices are rounded to the cent: repair OHLC geometry after rounding
    fixed = []
    for b in raw:
        o, h, l, c = map(float, (b.open, b.high, b.low, b.close))
        fixed.append(b._replace(high="%.2f" % max(o, h, l, c), low="%.2f" % min(o, h, l, c)))
    page = R["alpaca_adapter"].ParsedBarsPage(R["alpaca_adapter"].ADAPTER_VERSION, "a" * 64,
                                              datetime.datetime(2026, 6, 1, tzinfo=UTC), "b" * 64,
                                              tuple(fixed), None)
    model = R["alpaca_dataset"].AvailabilityModel("qie.bar-end-delay.v1", 1,
                                                  "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "c" * 64)
    ds = R["alpaca_dataset"].build_dataset((page,), model, (), datetime.datetime(2026, 6, 2, tzinfo=UTC))
    return ds, sessions


def main():
    nsessions = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    ds, sessions = build(nsessions, seed)
    first_open = min(v[0] for v in sessions.values())
    calls = []
    bt = R["backtest"]
    proxy = types.SimpleNamespace(**{k: getattr(bt, k) for k in dir(bt) if not k.startswith("__")})

    def recording(plan, replay, costs, assumptions):
        res = bt.simulate_trade(plan, replay, costs, assumptions)
        held = bt.simulate_trade(plan._replace(expires_at=replay.bars[-1].event_end), replay, costs, assumptions)
        nocost = bt.simulate_trade(plan, replay, bt.CostModel("0", "0", "0", "0", "0"), assumptions)
        calls.append((current["sid"], plan, res, held, nocost))
        return res
    proxy.simulate_trade = recording
    current = {"sid": None}
    st = R["strategies"]
    sproxy = types.SimpleNamespace(**{k: getattr(st, k) for k in dir(st) if not k.startswith("__")})
    for fname, sid in (("orb_long", "ORB_LONG_V1"), ("vwap_pullback_long", "VWAP_PULLBACK_LONG_V1"),
                       ("mean_reversion_long", "MEAN_REVERSION_LONG_V1")):
        def wrapper(context, spec, _f=getattr(st, fname), _sid=sid):
            current["sid"] = _sid
            return _f(context, spec)
        setattr(sproxy, fname, wrapper)
    modules = dict(R)
    modules["backtest"] = proxy
    modules["strategies"] = sproxy
    metrics = tuple(R["replay_pipeline"].UniverseMetric(s, "50000000", "5", "d" * 64, first_open) for s in SYMBOLS)
    catalysts = tuple(R["replay_pipeline"].CatalystEvidence(s, d, "NONE", sessions[d][0], "e" * 64)
                      for s in SYMBOLS for d in sessions)
    out = R["replay_pipeline"].generate(ds, metrics, catalysts, "SPY", modules, sessions)
    print("sessions=%d symbols=%d symbol-sessions=%d seed=%d" % (len(sessions), len(SYMBOLS),
                                                                 len(sessions) * len(SYMBOLS), seed))
    print("no_trade_counts (symbol-sessions without candidate, base spec):", out.no_trade_counts)
    by_strategy = collections.defaultdict(list)
    for sid, plan, res, held, nocost in calls:
        by_strategy[sid].append((plan, res, held, nocost))
    for series in out.base_series:
        vals = [float(o.net_r) for o in series.outcomes]
        print("%-24s base outcomes=%3d mean_netR=%s" % (
            series.strategy_id, len(vals), ("%.3f" % statistics.mean(vals)) if vals else "n/a"))
    for sid, rows in sorted(by_strategy.items()):
        reasons = collections.Counter(r.reason.value for unused, r, unused2, unused3 in rows)
        held_reasons = collections.Counter(h.reason.value for unused, r, h, unused3 in rows
                                           if r.outcome.value == "COMPLETED")
        held_r = [float(h.net_r_multiple) for unused, r, h, unused3 in rows
                  if r.outcome.value == "COMPLETED" and h.net_r_multiple is not None]
        done = [(r, n) for unused, r, unused2, n in rows if r.outcome.value == "COMPLETED"]
        bars = [r.bars_evaluated for r, n in done]
        drag = [float(n.net_r_multiple - r.net_r_multiple) for r, n in done
                if r.net_r_multiple is not None and n.net_r_multiple is not None]
        print("group %-22s signals(all specs)=%d pipeline reasons=%s" % (sid, len(rows), dict(reasons)))
        print("   same fills held to stop/target/close: reasons=%s mean_netR=%s (pipeline mean_netR=%s)" % (
            dict(held_reasons), ("%.3f" % statistics.mean(held_r)) if held_r else "n/a",
            ("%.3f" % statistics.mean([float(r.net_r_multiple) for unused, r, unused2, unused3 in rows
                                       if r.outcome.value == "COMPLETED"])) if held_r else "n/a"))
        if done:
            print("   completed=%d mean bars held=%.2f max=%d mean cost drag=%.3f R median=%.3f R" % (
                len(done), statistics.mean(bars), max(bars), statistics.mean(drag), statistics.median(drag)))


if __name__ == "__main__":
    main()
