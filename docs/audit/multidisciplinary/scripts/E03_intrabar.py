#!/usr/bin/env python3
"""E03 falsification (c): intrabar resolution, gaps and entry timing with
hand-built candles through the REAL backtest.simulate_trade.
Also quantifies two fill-model biases on zero-drift random walks with 1-minute
sub-paths (the 'true' path is known, so a resting limit order can be filled
exactly when touched).

Usage: python3 E03_intrabar.py --out FILE
"""

import argparse
import datetime
import json
import math
import os
import sys
import time

if "--hand-only" not in sys.argv:
    import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import E03_common as C  # noqa: E402

bt, pit = C.M["backtest"], C.M["point_in_time"]
UTC = C.UTC
BASE = datetime.datetime(2026, 10, 19, 14, 30, tzinfo=UTC)
COSTS0 = bt.CostModel("0", "0", "0", "0", "0")
PIPE = bt.CostModel("0", "1", "2", "0.03", "0")
ASSUME = bt.ExecutionAssumptions(1, 0, "1")


def bars_from(rows):
    out = []
    for i, (o, h, l, c) in enumerate(rows):
        s = BASE + datetime.timedelta(minutes=5 * i)
        out.append(pit.MarketBar("SYN", "IEX", "iex", 300, s, s + datetime.timedelta(minutes=5),
                                 s + datetime.timedelta(minutes=5, seconds=1), o, h, l, c,
                                 1e4, 100, "RAW", "v1"))
    return out


def run(rows, stop, target, k=0, expiry_min=60, limit=None, costs=COSTS0):
    bars = bars_from(rows)
    ds = bt.build_replay_dataset("hand", bars, BASE + datetime.timedelta(hours=8), "a" * 64, "b" * 64)
    dec = bars[k].available_at
    plan = bt.TradePlan(bt.PLAN_SCHEMA, "s", "RESEARCH_ONLY", "SYN", "LONG", dec,
                        dec + datetime.timedelta(minutes=expiry_min), str(stop), str(target),
                        "1", "50", "b" * 64, None if limit is None else str(limit), bars[-1].event_start)
    r = bt.simulate_trade(plan, ds, costs, ASSUME)
    return {"outcome": r.outcome.value, "reason": r.reason.value,
            "entry_at": None if r.entry_at is None else r.entry_at.strftime("%H:%M"),
            "entry": None if r.entry_reference is None else str(r.entry_reference),
            "exit": None if r.exit_reference is None else str(r.exit_reference),
            "exit_at": None if r.exit_at is None else r.exit_at.strftime("%H:%M"),
            "qty": str(r.quantity),
            "net_r": None if r.net_r_multiple is None else "%.4f" % r.net_r_multiple}


FLAT = (20.0, 20.05, 19.95, 20.0)


def hand_cases():
    cases = {}
    # signal bar 0 (14:30-14:35, available 14:35:01); bar 1 skipped by latency; entry bar 2 open
    cases["entry_timing_signal_close_next_next_open"] = run(
        [FLAT, (20.0, 20.1, 19.9, 20.0), (20.2, 20.25, 20.15, 20.2), FLAT, FLAT], 19.5, 21.0, expiry_min=10)
    # same bar touches stop and target -> stop first
    cases["same_bar_stop_and_target"] = run(
        [FLAT, FLAT, (20.0, 21.5, 19.4, 20.0), FLAT], 19.5, 21.0)
    # gap down through stop at bar open after entry
    cases["gap_through_stop_after_entry"] = run(
        [FLAT, FLAT, (20.0, 20.05, 19.95, 20.0), (19.2, 19.3, 19.1, 19.25), FLAT], 19.5, 21.0)
    # gap up through target: exit is booked at target, not at the better open
    cases["gap_through_target_after_entry"] = run(
        [FLAT, FLAT, (20.0, 20.05, 19.95, 20.0), (21.6, 21.7, 21.5, 21.6), FLAT], 19.5, 21.0)
    # entry bar opens below stop (gap before entry) -> trade silently dropped (PLAN_INVALID)
    cases["gap_below_stop_before_entry"] = run(
        [FLAT, FLAT, (19.3, 19.35, 19.0, 19.1), FLAT], 19.5, 21.0, limit=20.0)
    # limit 20.00: bar 2 opens 20.10 and trades down to 19.90 (touches limit) -> no fill in model
    cases["limit_touched_intrabar_not_filled"] = run(
        [FLAT, FLAT, (20.10, 20.12, 19.90, 20.08), (20.3, 20.4, 20.2, 20.3), FLAT], 19.5, 21.0,
        limit=20.0, expiry_min=15)
    # limit 20.00: bar 2 trades through the limit; bar 3 opens 19.80 -> fill at 19.80 (better than limit)
    cases["limit_filled_at_open_below_limit"] = run(
        [FLAT, FLAT, (20.10, 20.12, 19.75, 19.80), (19.80, 19.85, 19.7, 19.8), FLAT, FLAT], 19.5, 21.0,
        limit=20.0, expiry_min=20)
    # expiry semantics: VWAP-like 10-min expiry with limit -> held one bar then EXPIRED at prev close
    cases["signal_expiry_is_position_time_stop"] = run(
        [FLAT, FLAT, (20.0, 20.3, 19.95, 20.25), (20.25, 20.9, 20.2, 20.8), (20.8, 21.2, 20.7, 21.1), FLAT],
        19.5, 21.0, limit=20.0, expiry_min=10)
    # stop at 19.5 touched intrabar: exit exactly at the stop (no stop slippage beyond cost bps)
    cases["stop_touched_exit_at_stop_price"] = run(
        [FLAT, FLAT, (20.0, 20.05, 19.0, 19.2), FLAT], 19.5, 21.0, costs=PIPE)
    return cases


def random_walk_biases(n=20000, seed=7):
    """Compare model fills vs a resting limit filled when the 1-minute path touches it."""
    rng = np.random.default_rng(seed)
    sigma = 0.0015 / math.sqrt(5)
    better = []      # model entry - limit (negative = model price better than limit)
    model_fill = touch_fill = 0
    dropped_gap = 0
    for unused in range(n):
        p0 = 20.0
        # decision at end of bar 0; limit = close of bar 0 = p0; bars 1..3 (15 min) eligible
        mins = p0 * np.exp(np.cumsum(rng.normal(0, sigma, 20)))
        bar_open = [p0, mins[4], mins[9], mins[14]]
        limit = p0
        touched = mins[:15].min() <= limit       # real resting order from bar 1 start
        # model: entry bars start >= decision + 1 s -> bars 2,3 (bar 1 skipped); fill at open <= limit
        filled = None
        for b in (2, 3):
            if bar_open[b] <= limit:
                filled = bar_open[b]
                break
        stop = limit * (1 - 0.0015 * math.sqrt(6))
        if filled is not None:
            if filled <= stop:
                dropped_gap += 1
            model_fill += 1
            better.append(filled - limit)
        touch_fill += touched
    better = np.array(better)
    return {"samples": n, "seed": seed,
            "touch_fill_rate_resting_limit": touch_fill / n,
            "model_fill_rate": model_fill / n,
            "model_mean_entry_minus_limit_bps": float(better.mean() / 20.0 * 1e4),
            "model_median_entry_minus_limit_bps": float(np.median(better) / 20.0 * 1e4),
            "model_entry_improvement_in_R_mean": float((-better).mean() / (20.0 * 0.0015 * math.sqrt(6))),
            "model_fills_opening_below_stop_dropped": dropped_gap,
            "note": "positive improvement = model buys below its own limit price; a resting "
                    "limit touched earlier would have filled at the limit"}


def paired_fill_bias(phi, n=20000, seed=11, target_r=1.5):
    """Same signal, two executions. Minute returns AR(1) with coefficient phi.
    Signal bar 0 = minutes 0-4, limit = its close, decision 5:01, window to 20:01.
    MODEL (backtest rules): fills only at the open of bars 2/3 (min 10/15) if
    open <= limit, at that open; exits STOP-first on 5-min OHLC; time exit at the
    close of the last bar ending <= 20:00.
    RESTING LIMIT: live from 5:01, fills at the limit at the first minute whose
    low <= limit; then stop/target on the minute path; time exit at minute 20.
    Zero costs. Stop = limit*(1 - 0.0015*sqrt(6)); target = limit + target_r*risk.
    """
    rng = np.random.default_rng(seed)
    sigma = 0.0015 / math.sqrt(5)
    rm, rr = [], []
    for unused in range(n):
        eps = rng.normal(0, sigma, 25)
        ret = np.empty(25)
        prev = 0.0
        for i in range(25):
            prev = phi * prev + eps[i]
            ret[i] = prev
        px = 20.0 * np.exp(np.cumsum(ret))          # minute closes 0..24
        opens = np.concatenate([[20.0], px[:-1]])
        lows = np.minimum(opens, px)
        highs = np.maximum(opens, px)
        limit = px[4]
        stop = limit * (1 - 0.0015 * math.sqrt(6))
        risk = limit - stop
        target = limit + target_r * risk
        # model on 5-min bars 2 (min 10-14) and 3 (min 15-19)
        def bar(b):
            sl = slice(5 * b, 5 * b + 5)
            return opens[5 * b], highs[sl].max(), lows[sl].min(), px[5 * b + 4]
        mr = None
        for b in (2, 3):
            o, h, l, c = bar(b)
            if o <= limit:
                entry = o
                if not stop < entry < target:
                    break
                exit_p = None
                for bb in range(b, 4):
                    o2, h2, l2, c2 = bar(bb)
                    if l2 <= stop:
                        exit_p = min(stop, o2)
                        break
                    if h2 >= target:
                        exit_p = target
                        break
                if exit_p is None:
                    exit_p = bar(3)[3]
                mr = (exit_p - entry) / (entry - stop)
                break
        # resting limit on the minute path from minute 5
        xr = None
        for m in range(5, 20):
            if lows[m] <= limit:
                fill = min(limit, opens[m])
                exit_p = None
                for mm in range(m + 1, 20):
                    if lows[mm] <= stop:
                        exit_p = min(stop, opens[mm])
                        break
                    if highs[mm] >= target:
                        exit_p = max(target, opens[mm]) if opens[mm] >= target else target
                        break
                if exit_p is None:
                    exit_p = px[19]
                xr = (exit_p - fill) / (fill - stop) if fill > stop else -1.0
                break
        rm.append(np.nan if mr is None else mr)
        rr.append(np.nan if xr is None else xr)
    rm, rr = np.array(rm), np.array(rr)
    both = ~np.isnan(rm) & ~np.isnan(rr)
    return {"phi": phi, "samples": n, "seed": seed,
            "model_fill_rate": float((~np.isnan(rm)).mean()),
            "resting_fill_rate": float((~np.isnan(rr)).mean()),
            "model_mean_R_per_trade": float(np.nanmean(rm)),
            "resting_mean_R_per_trade": float(np.nanmean(rr)),
            "paired_mean_R_difference_model_minus_resting": float((rm[both] - rr[both]).mean()),
            "paired_count": int(both.sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--hand-only", action="store_true")
    a = ap.parse_args()
    if a.hand_only:
        data = json.dumps(hand_cases(), indent=2)
        with open(a.out, "w") as fh:
            fh.write(data)
        print(data)
        return
    t0 = time.time()
    out = {"command": " ".join(sys.argv), "hand_cases": hand_cases(),
           "random_walk_fill_bias": random_walk_biases(),
           "paired_fill_bias": [paired_fill_bias(phi) for phi in (0.0, -0.15, 0.15)]}
    out["duration_seconds"] = round(time.time() - t0, 2)
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
