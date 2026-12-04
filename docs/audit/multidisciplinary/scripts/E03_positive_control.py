#!/usr/bin/env python3
"""E03 falsification (b): positive control / power of the REAL certification chain.

Outcome-level synthetic strategies with a KNOWN net expectancy per trade
(net of costs) are pushed through quant_orchestrator.run (real walk-forward,
quant_metrics, block bootstrap, certification, experiment registry).

dist=binary : net R in {+1.5, -1} with P(win) = (mu + 1) / 2.5  (sd ~1.22 R)
dist=mixed  : 45 % resolved trades (+1.5/-1 at break-even odds), 55 % time
              exits ~ N(0, 0.35); then + mu on every trade  (sd ~0.85 R)
Neighbours: two variants sharing 85 % of the base outcomes (redraw 15 %).

Usage: python3 E03_positive_control.py --seeds 50 --out FILE
"""

import argparse
import itertools
import json
import multiprocessing
import os
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import E03_common as C  # noqa: E402

EDGES = (0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40)
FREQS = (1.0, 0.6)
LENGTHS = (640, 1015, 1520)


def draw(rng, dist, mu, n):
    if dist == "binary":
        p = (mu + 1) / 2.5
        return np.where(rng.random(n) < p, 1.5, -1.0)
    resolved = rng.random(n) < 0.45
    binary = np.where(rng.random(n) < 0.4, 1.5, -1.0)
    timed = rng.normal(0, 0.35, n)
    return np.where(resolved, binary, timed) + mu


def one(args):
    dist, mu, freq, length, seed = args
    rng = np.random.default_rng(zlib.crc32(repr((dist, mu, freq, length, seed)).encode()))
    sessions = C.trading_sessions(length)
    trade = rng.random(length) < freq
    base = np.where(trade, draw(rng, dist, mu, length), np.nan)
    nbs = []
    for unused in range(2):
        nb = base.copy()
        redraw = trade & (rng.random(length) < 0.15)
        nb[redraw] = draw(rng, dist, mu, int(redraw.sum()))
        nbs.append(nb)
    res = C.run_real(sessions, base, nbs)
    d = res.decision
    return {"dist": dist, "mu": mu, "freq": freq, "length": length, "seed": seed,
            "outcome": d.outcome.value, "reasons": [x.value for x in d.reasons],
            "holdout_opened": res.holdout_evaluated, "total_n": d.total_effective_trades,
            "realized_mean": float(np.nanmean(base))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=50)
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    jobs = [("binary", mu, f, L, s) for mu, f, L, s in
            itertools.product(EDGES, FREQS, LENGTHS, range(a.seeds))]
    jobs += [("mixed", mu, 1.0, L, s) for mu, L, s in
             itertools.product(EDGES, LENGTHS, range(a.seeds))]
    with multiprocessing.Pool(a.procs) as pool:
        rows = pool.map(one, jobs, chunksize=4)
    cells = {}
    for r in rows:
        key = "%s|mu=%.2f|f=%.1f|L=%d" % (r["dist"], r["mu"], r["freq"], r["length"])
        c = cells.setdefault(key, {"n": 0, "pass": 0, "holdout_opened": 0, "insufficient": 0,
                                   "reasons": {}})
        c["n"] += 1
        c["pass"] += r["outcome"] == "QUANT_GATE_PASS"
        c["insufficient"] += r["outcome"] == "INSUFFICIENT_EVIDENCE"
        c["holdout_opened"] += r["holdout_opened"]
        for x in r["reasons"]:
            c["reasons"][x] = c["reasons"].get(x, 0) + 1
    for c in cells.values():
        c["pass_rate"] = c["pass"] / c["n"]
    out = {"command": " ".join(sys.argv), "seeds_per_cell": a.seeds,
           "duration_seconds": round(time.time() - t0, 1), "cells": cells}
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    for k in sorted(cells):
        c = cells[k]
        print("%-34s pass=%.2f holdout_opened=%.2f insuff=%.2f" % (
            k, c["pass_rate"], c["holdout_opened"] / c["n"], c["insufficient"] / c["n"]))
    print("duration", out["duration_seconds"])


if __name__ == "__main__":
    main()
