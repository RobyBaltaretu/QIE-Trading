#!/usr/bin/env python3
"""E03 falsification (a): negative control with data snooping, bar level.

Synthetic zero-drift 5-minute random walks -> random-time long entries with 20
parameter variants (target R, stop width, expiry, market/limit entry) -> trade
outcomes from an exact float replica of backtest.simulate_trade (verified
against the real function on every run with --verify N) -> REAL
validation/quant_metrics/bootstrap/certification/experiment_registry chain via
quant_orchestrator.run.

Usage:
  python3 E03_negative_control.py --seeds 0:150 --costs pipeline --sessions 640 --out FILE
  python3 E03_negative_control.py --seeds 0:20 --drift-bps 3 ...   (bar-level positive control)
"""

import argparse
import datetime
import json
import math
import multiprocessing
import os
import random
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import E03_common as C  # noqa: E402

BARS = 78
SIGMA_BAR = 0.0015          # ~1.3 % daily vol
COSTS = {"pipeline": ("0", "1", "2", "0.03", "0"), "zero": ("0", "0", "0", "0", "0")}
BASE_T = datetime.datetime(2024, 1, 2, 14, 30, tzinfo=C.UTC)

# 20 snooped variants: (target_r, stop_mult, expiry_minutes, limit_entry)
VARIANTS = []
for tr in ("1.0", "1.5", "2.0", "2.5"):
    for sm, ex, lim in ((1, 15, True), (2, 30, False), (2, 60, True), (3, 120, False), (3, 390, True)):
        VARIANTS.append((tr, sm, ex, lim))


def make_session(rng, drift_bps):
    """Return arrays o,h,l,c (78 bars) built from 5 one-minute steps per bar."""
    p0 = rng.uniform(15, 45)
    steps = rng.normal(0, SIGMA_BAR / math.sqrt(5), size=(BARS, 5))
    o = np.empty(BARS); h = np.empty(BARS); l = np.empty(BARS); c = np.empty(BARS)
    price = p0
    for i in range(BARS):
        path = price * np.exp(np.cumsum(steps[i]))
        o[i] = round(price, 4)
        c[i] = round(path[-1], 4)
        h[i] = round(max(price, path.max()), 4)
        l[i] = round(min(price, path.min()), 4)
        price = c[i]
    return o, h, l, c, drift_bps


def apply_drift(o, h, l, c, k, drift_bps):
    """Known edge for the positive control: add drift to bars after decision bar k."""
    if not drift_bps:
        return o, h, l, c
    o, h, l, c = o.copy(), h.copy(), l.copy(), c.copy()
    for i in range(k + 1, BARS):
        f = (1 + drift_bps / 1e4) ** (i - k)
        o[i] = round(o[i] * f, 4); h[i] = round(h[i] * f, 4)
        l[i] = round(l[i] * f, 4); c[i] = round(c[i] * f, 4)
        h[i] = max(h[i], o[i], c[i]); l[i] = min(l[i], o[i], c[i])
    return o, h, l, c


def plan_prices(c, k, tr, sm):
    close = c[k]
    risk = sm * SIGMA_BAR * close * math.sqrt(6)
    stop = round(close - risk, 4)
    target = round(close + float(tr) * risk, 4)
    return close, stop, target


def fast_trade(o, h, l, c, k, stop, target, limit, expiry_min, costs):
    """Float replica of backtest.simulate_trade for this geometry.

    Bar i spans [5i, 5i+5) minutes; available at end + 1 s; decision = avail(k);
    latency 1 s; whole shares; risk budget 1; max notional 50.
    Returns (reason, net_r) or (abstain_reason, nan).
    """
    dec = 5 * (k + 1) + 1 / 60.0
    expiry = min(dec + expiry_min, 5 * BARS)
    earliest = dec + 1 / 3600.0
    j = None
    for i in range(k + 1, BARS):
        start, end = 5 * i, 5 * i + 5
        if start >= earliest and start < expiry and (limit is None or o[i] <= limit) \
                and (limit is None or end <= expiry):
            j = i
            break
    if j is None:
        return "NO_ENTRY", float("nan")
    entry = o[j]
    if not stop < entry < target:
        return "PLAN_INVALID", float("nan")
    com, spr, slp, reg, fix = (float(x) for x in costs)
    var_bps = (com + spr + slp) / 1e4

    def cost(e, x, q):
        return (e * q + x * q) * var_bps + x * q * reg / 1e4 + 2 * fix
    upr = entry - stop
    one = cost(entry, stop, 1)
    if 1 <= 2 * fix:
        return "INSUFFICIENT_RISK_BUDGET", float("nan")
    q = min((1 - 2 * fix) / (upr + one - 2 * fix), 50 / entry)
    q = math.floor(q + 1e-12)
    if q <= 0:
        return "INSUFFICIENT_RISK_BUDGET", float("nan")
    if entry * q < 1:
        return "INSUFFICIENT_NOTIONAL", float("nan")
    exit_price = None
    for i in range(j, BARS):
        end = 5 * i + 5
        if limit is not None and end > expiry:
            exit_price, reason = c[i - 1], "EXPIRED"
            break
        if l[i] <= stop:
            exit_price, reason = min(stop, o[i]), "STOP"
            break
        if h[i] >= target:
            exit_price, reason = target, "TARGET"
            break
        if end >= expiry:
            exit_price, reason = c[i], "EXPIRED"
            break
    if exit_price is None:
        return "DATA_INCOMPLETE", float("nan")
    net = (exit_price - entry) * q - cost(entry, exit_price, q)
    init = upr * q + cost(entry, stop, q)
    return reason, net / init


def real_trade(o, h, l, c, k, stop, target, limit, expiry_min, costs):
    bt, pit = C.M["backtest"], C.M["point_in_time"]
    bars = []
    for i in range(BARS):
        s = BASE_T + datetime.timedelta(minutes=5 * i)
        bars.append(pit.MarketBar("SYN", "IEX", "iex", 300, s, s + datetime.timedelta(minutes=5),
                                  s + datetime.timedelta(minutes=5, seconds=1), float(o[i]), float(h[i]),
                                  float(l[i]), float(c[i]), 1e4, 100, "RAW", "v1"))
    ds = bt.build_replay_dataset("syn", bars, BASE_T + datetime.timedelta(hours=8), "a" * 64, "b" * 64)
    dec = bars[k].available_at
    close_t = BASE_T + datetime.timedelta(minutes=5 * BARS)
    exp = min(dec + datetime.timedelta(minutes=expiry_min), close_t)
    plan = bt.TradePlan(bt.PLAN_SCHEMA, "s", "RESEARCH_ONLY", "SYN", "LONG", dec, exp,
                        "%.4f" % stop, "%.4f" % target, "1", "50", "b" * 64,
                        None if limit is None else "%.4f" % limit)
    res = bt.simulate_trade(plan, ds, bt.CostModel(*costs), bt.ExecutionAssumptions(1, 0, "1"))
    if res.outcome.value != "COMPLETED":
        return res.reason.value, float("nan")
    return res.reason.value, float(res.net_r_multiple)


def seed_run(args):
    seed, n_sessions, cost_key, drift_bps, verify = args
    rng = np.random.default_rng(10_000 + seed)
    costs = COSTS[cost_key]
    sessions = C.trading_sessions(n_sessions)
    nv = len(VARIANTS)
    base = np.full((nv, n_sessions), np.nan)
    nbs = np.full((nv, 2, n_sessions), np.nan)
    reasons = {}
    mismatches = 0
    checked = 0
    for s in range(n_sessions):
        o, h, l, c, unused = make_session(rng, drift_bps)
        k = int(rng.integers(3, 66))
        o, h, l, c = apply_drift(o, h, l, c, k, drift_bps)
        for v, (tr, sm, ex, lim) in enumerate(VARIANTS):
            for slot, trv in enumerate((tr, "%.1f" % (float(tr) - 0.1), "%.1f" % (float(tr) + 0.1))):
                close, stop, target = plan_prices(c, k, trv, sm)
                limit = close if lim else None
                reason, r = fast_trade(o, h, l, c, k, stop, target, limit, ex, costs)
                if slot == 0:
                    base[v, s] = r
                    reasons[reason] = reasons.get(reason, 0) + 1
                    if verify and checked < verify and rng.random() < 0.05:
                        rr, rv = real_trade(o, h, l, c, k, stop, target, limit, ex, costs)
                        checked += 1
                        if rr != reason or (not (math.isnan(r) and math.isnan(rv))
                                            and abs(r - rv) > 1e-9):
                            mismatches += 1
                else:
                    nbs[v, slot - 1, s] = r
    results = []
    for v in range(nv):
        res = C.run_real(sessions, base[v], [nbs[v, 0], nbs[v, 1]], "S%d" % v, v + 1)
        d = res.decision
        valid = base[v][~np.isnan(base[v])]
        results.append({
            "variant": v, "outcome": d.outcome.value,
            "reasons": [x.value for x in d.reasons], "holdout_opened": res.holdout_evaluated,
            "n_trades": int(len(valid)), "mean_r": float(valid.mean()) if len(valid) else None,
            "folds": [(f.effective_trades, f.net_expectancy_r, f.ci_lower_r, f.profit_factor[:6],
                       f.max_drawdown_r, f.parameter_stability_pass) for f in res.evidence.folds],
        })
    return {"seed": seed, "results": results, "reasons": reasons,
            "verify_checked": checked, "verify_mismatches": mismatches}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0:20")
    ap.add_argument("--sessions", type=int, default=640)
    ap.add_argument("--costs", default="pipeline", choices=sorted(COSTS))
    ap.add_argument("--drift-bps", type=float, default=0.0)
    ap.add_argument("--verify", type=int, default=15, help="real simulate_trade checks per seed")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split(":"))
    t0 = time.time()
    jobs = [(s, a.sessions, a.costs, a.drift_bps, a.verify) for s in range(lo, hi)]
    with multiprocessing.Pool(a.procs) as pool:
        out = pool.map(seed_run, jobs)
    flat = [r for o in out for r in o["results"]]
    summary = {
        "command": " ".join(sys.argv), "seeds": [lo, hi], "sessions": a.sessions,
        "costs": a.costs, "drift_bps": a.drift_bps, "variants": len(VARIANTS),
        "experiments": len(flat),
        "pass_rate_per_experiment": sum(r["outcome"] == "QUANT_GATE_PASS" for r in flat) / len(flat),
        "seeds_with_any_pass": sum(any(r["outcome"] == "QUANT_GATE_PASS" for r in o["results"]) for o in out),
        "holdout_opened_rate": sum(r["holdout_opened"] for r in flat) / len(flat),
        "seeds_with_any_holdout_opened": sum(any(r["holdout_opened"] for r in o["results"]) for o in out),
        "outcomes": {k: sum(r["outcome"] == k for r in flat) for k in
                     ("QUANT_GATE_PASS", "REJECT", "INSUFFICIENT_EVIDENCE")},
        "mean_trades_per_experiment": float(np.mean([r["n_trades"] for r in flat])),
        "mean_net_r_all": float(np.nanmean([r["mean_r"] for r in flat if r["mean_r"] is not None])),
        "best_variant_mean_r_avg": float(np.mean([max(r["mean_r"] for r in o["results"] if r["mean_r"] is not None) for o in out])),
        "fold_level": {},
        "verify_checked": sum(o["verify_checked"] for o in out),
        "verify_mismatches": sum(o["verify_mismatches"] for o in out),
        "replay_reasons": {},
        "duration_seconds": round(time.time() - t0, 1),
    }
    folds = [f for r in flat for f in r["folds"]]
    summary["fold_level"] = {
        "folds": len(folds),
        "ci_lower_positive_rate": sum(float(f[2]) > 0 for f in folds) / max(1, len(folds)),
        "pf_ge_1_3_rate": sum(float(f[3]) >= 1.3 for f in folds) / max(1, len(folds)),
        "dd_le_10_rate": sum(float(f[4]) <= 10 for f in folds) / max(1, len(folds)),
        "stability_pass_rate": sum(bool(f[5]) for f in folds) / max(1, len(folds)),
    }
    for o in out:
        for k2, v2 in o["reasons"].items():
            summary["replay_reasons"][k2] = summary["replay_reasons"].get(k2, 0) + v2
    with open(a.out, "w") as fh:
        json.dump({"summary": summary, "per_seed": out}, fh)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
