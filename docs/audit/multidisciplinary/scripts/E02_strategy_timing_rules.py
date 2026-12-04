#!/usr/bin/env python3
"""E02 audit script: operational timing rules of the QIE research strategies and replay.

Read-only; imports repo modules without altering them; synthetic bars only.
Checks:
  A. ORB fires on a late re-break (15:50 bar) with expiry clipped to the close.
  B. ORB re-entry: break, fall back below the range, break again -> second CANDIDATE.
  C. Replay holding period: with entry_limit set, backtest.simulate_trade exits as
     EXPIRED at the signal expiry (15 min for ORB), so the "trade" lasts <= 2 bars.
  D. Monte Carlo (driftless random walk, NOT evidence of edge): outcome mix of an
     ORB-like plan (stop 1.64 x ATR5, target 1.5R) under the 15-minute expiry vs a
     hypothetical hold until 15:55.
  E. Mean-reversion reward:risk at the minimum deviation (target = VWAP).

Usage: python3 docs/audit/multidisciplinary/scripts/E02_strategy_timing_rules.py
"""

import datetime
import importlib.util
import json
import os
import random
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
UTC = datetime.timezone.utc
DAY_OPEN = datetime.datetime(2026, 7, 6, 13, 30, tzinfo=UTC)   # 09:30 ET (EDT)
DAY_CLOSE = datetime.datetime(2026, 7, 6, 20, 0, tzinfo=UTC)   # 16:00 ET


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e02_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pit = load("qie-research", "point_in_time")
strategies = load("qie-research", "strategies")
backtest = load("qie-research", "backtest")


def bar(i, o, h, l, c, v=1000):
    start = DAY_OPEN + datetime.timedelta(minutes=5 * i)
    end = start + datetime.timedelta(minutes=5)
    return pit.MarketBar("TEST", "XNAS", "IEX", 300, start, end, end + datetime.timedelta(seconds=1),
                         o, h, l, c, v, 10, "RAW", "ca-v1")


def ctx(rows, **kw):
    values = dict(symbol="TEST", decision_at=rows[-1].available_at, session_open=DAY_OPEN,
                  session_close=DAY_CLOSE, bars=tuple(rows), market_snapshot_hash="a" * 64,
                  feature_vector_hash="b" * 64, regime_result_hash="c" * 64,
                  regime_primary="UPWARD_TREND", regime_compatibility="COMPATIBLE",
                  catalyst_state="NONE", relative_volume20="1.2")
    values.update(kw)
    return strategies.StrategyContext(**values)


def flat_day(n, price=20.0):
    rows = [bar(0, price, price + 0.20, price - 0.20, price)]   # range 19.80-20.20
    for i in range(1, n):
        rows.append(bar(i, price, price + 0.10, price - 0.10, price))
    return rows


def check_a():
    rows = flat_day(77)                          # bar 76 = 15:50-15:55
    rows[76] = bar(76, 20.0, 20.40, 19.95, 20.30)
    sig = strategies.orb_long(ctx(rows))
    return {"status": sig.status.value, "decision_at_utc": sig.decision_at.isoformat(),
            "expires_at_utc": sig.expires_at.isoformat(), "entry": sig.entry_price,
            "stop": sig.stop_price, "target": sig.target_price,
            "note": "15:55 ET decision, expiry clipped to 16:00 ET close; no entry cutoff in strategy"}


def check_b():
    rows = flat_day(8)
    rows[3] = bar(3, 20.1, 20.40, 20.05, 20.30)   # first break
    rows[4] = bar(4, 20.3, 20.30, 19.90, 19.95)   # back inside the range
    first = strategies.orb_long(ctx(rows[:4]))
    rows[5] = bar(5, 19.95, 20.40, 19.90, 20.35)  # second break
    second = strategies.orb_long(ctx(rows[:6]))
    return {"first_break_bar3": first.status.value, "rebreak_bar5": second.status.value,
            "rebreak_reasons": list(second.reasons)}


def plan_from(sig, rows):
    replay = backtest.build_replay_dataset("e02", rows, rows[-1].available_at, "d" * 64, sig.market_snapshot_hash)
    plan = backtest.TradePlan(backtest.PLAN_SCHEMA, sig.signal_hash, "RESEARCH_ONLY", sig.symbol, "LONG",
                              sig.decision_at, sig.expires_at, sig.stop_price, sig.target_price, "1", "50",
                              sig.market_snapshot_hash, sig.entry_price,
                              DAY_OPEN + datetime.timedelta(hours=6, minutes=25))
    return plan, replay


COSTS = backtest.CostModel("0", "1", "2", "0.03", "0")   # as replay_pipeline.py:207
ASSUME = backtest.ExecutionAssumptions(1, 0, "1")         # as replay_pipeline.py:208


def check_c():
    rows = flat_day(78)
    rows[3] = bar(3, 20.1, 20.40, 20.05, 20.30)
    cont = list(rows)
    for i in range(4, 78):                        # continuation: every open above the limit
        p = 20.30 + 0.02 * (i - 3)
        cont[i] = bar(i, p - 0.01, p + 0.03, p - 0.03, p)
    sig = strategies.orb_long(ctx(rows[:4]))
    plan, replay = plan_from(sig, cont)
    res_cont = backtest.simulate_trade(plan, replay, COSTS, ASSUME)
    for i in range(4, 78):                        # small pullback then slow grind (no stop, no 1.5R)
        p = 20.28 + 0.01 * (i - 4)
        rows[i] = bar(i, p - 0.01, p + 0.03, p - 0.03, p)
    plan, replay = plan_from(sig, rows)
    res = backtest.simulate_trade(plan, replay, COSTS, ASSUME)
    return {"continuation_case_reason": res_cont.reason.value,
            "signal_decision_at": sig.decision_at.isoformat(), "signal_expires_at": sig.expires_at.isoformat(),
            "signal_bar": "bar 3 (09:45-09:50 ET)", "entry_at": res.entry_at.isoformat() if res.entry_at else None,
            "exit_at": res.exit_at.isoformat() if res.exit_at else None, "reason": res.reason.value,
            "bars_evaluated": res.bars_evaluated, "entry": str(res.entry_reference),
            "exit": str(res.exit_reference), "net_r": str(res.net_r_multiple),
            "note": "entry skips the bar starting at decision; expiry only cancels entry, exit uses stop/target/flat-by"}


def random_day(rng, sigma_min, price=20.0, nbars=78):
    rows, p = [], price
    for i in range(nbars):
        o = p
        path = [o]
        for _ in range(5):
            p = max(0.5, p + rng.gauss(0, sigma_min))
            path.append(p)
        rows.append(bar(i, round(o, 2), round(max(path), 2), round(min(path), 2), round(p, 2)))
    return rows


def check_d(n=400, seed=7):
    rng = random.Random(seed)
    counts = {"flat_15m_counterfactual": {}, "hold_to_1555": {}}
    hold_bars = {"flat_15m_counterfactual": [], "hold_to_1555": []}
    for _ in range(n):
        rows = random_day(rng, 0.02)
        trs = [r.high - r.low for r in rows[:6]]
        atr = sum(trs) / len(trs)
        k = 6
        entry = rows[k - 1].close
        stop = round(entry - 1.64 * atr, 2)
        target = round(entry + 1.5 * (entry - stop), 2)
        if not stop < entry < target:
            continue
        decision = rows[k - 1].available_at
        for label, exit_by in (("flat_15m_counterfactual", rows[k + 4].event_start),
                               ("hold_to_1555", DAY_OPEN + datetime.timedelta(hours=6, minutes=25))):
            replay = backtest.build_replay_dataset("mc", rows, rows[-1].available_at, "d" * 64, "e" * 64)
            entry_valid_until = decision + datetime.timedelta(minutes=15)
            plan = backtest.TradePlan(backtest.PLAN_SCHEMA, "s", "RESEARCH_ONLY", "TEST", "LONG",
                                      decision, entry_valid_until, str(stop), str(target), "1", "50",
                                      "e" * 64, str(entry), exit_by)
            res = backtest.simulate_trade(plan, replay, COSTS, ASSUME)
            key = res.reason.value
            counts[label][key] = counts[label].get(key, 0) + 1
            hold_bars[label].append(res.bars_evaluated)
    return {"paths": n, "model": "driftless Gaussian random walk, 1-min sigma $0.02 on $20, stop 1.64xATR5, target 1.5R",
            "outcome_counts": counts,
            "mean_bars_held": {k: round(sum(v) / len(v), 2) for k, v in hold_bars.items() if v},
            "caveat": "synthetic; compares explicit flat-by deadlines with the same entry TTL, not profitability"}


def check_e():
    rows = []
    for i in range(21):
        rows.append(bar(i, 20.0, 20.05, 19.95, 20.0, 1000))
    rows[20] = bar(20, 19.90, 19.95, 19.85, 19.94, 1000)   # bullish bar below VWAP
    sig = strategies.mean_reversion_long(ctx(rows, regime_primary="SIDEWAYS"))
    out = {"status": sig.status.value, "reasons": list(sig.reasons)}
    if sig.status.value == "CANDIDATE":
        e, s, t = (Decimal(x) for x in (sig.entry_price, sig.stop_price, sig.target_price))
        out.update(entry=str(e), stop=str(s), target=str(t), reward_risk=str(((t - e) / (e - s)).quantize(Decimal("0.01"))),
                   reward_usd=str(t - e), risk_usd=str(e - s))
    return out


def main():
    out = {"A_late_orb": check_a(), "B_reentry": check_b(), "C_replay_holding": check_c(),
           "D_monte_carlo_expiry": check_d(), "E_mean_reversion_rr": check_e()}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
