#!/usr/bin/env python3
"""E01 audit script: regime labels versus volatility under a driftless random walk.

Uses the real features.compute_core_features and regime.classify_regime with the
same observation mapping as replay_pipeline._context (21-bar window, symbol
return = last close / first close of the window, flat benchmark, liquidity gate
passed). Under a random walk there is no trend and no mean reversion, so any
UPWARD_TREND / SIDEWAYS label is a false positive of the "regime" concept; the
point is to show how label frequencies depend on the volatility level because
thresholds are absolute bps, not volatility-scaled.

Run: python3 -I docs/audit/multidisciplinary/scripts/E01_regime_vol.py
"""
import collections
import datetime
import importlib.util
import math
import os
import random

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
UTC = datetime.timezone.utc


def load(name):
    spec = importlib.util.spec_from_file_location("e01_" + name, os.path.join(ROOT, "qie-research", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pit, features, regime = load("point_in_time"), load("features"), load("regime")
START = datetime.datetime(2026, 7, 6, 13, 30, tzinfo=UTC)


def window(rng, sigma):
    rows, p = [], 30.0
    for i in range(21):
        t = START + datetime.timedelta(minutes=5 * i)
        c = p * math.exp(rng.gauss(0, sigma))
        h, l = max(p, c) * (1 + sigma / 4), min(p, c) * (1 - sigma / 4)
        rows.append(pit.MarketBar("SYM", "IEX", "IEX", 300, t, t + datetime.timedelta(minutes=5),
                                  t + datetime.timedelta(minutes=5, seconds=1), p, h, l, c,
                                  10000.0, 100, "RAW", "ca-v1"))
        p = c
    return tuple(rows)


def main():
    rng = random.Random(11)
    print("per-bar sigma (bps) -> share of regime labels over 2000 random-walk windows (21 x 5m bars)")
    for sigma_bps in (6, 10, 15, 25, 40, 60):
        counts = collections.Counter()
        for unused in range(2000):
            rows = window(rng, sigma_bps / 1e4)
            src = pit.SourceRecord("fixture", "ds", "IEX", rows[-1].available_at, "fixture://x", "a" * 64, "TEST_ONLY")
            snap = pit.build_market_snapshot("s", rows, src, rows[-1].available_at, "u", required_bars=21)
            vec = features.compute_core_features(snap)
            vals = {v.name: v.value for v in vec.values}
            sym_ret = format((rows[-1].close / rows[0].close - 1) * 1e4, "f")
            res = regime.classify_regime(regime.RegimeObservation(
                "SYM", rows[-1].available_at, vec.vector_hash, sym_ret, "0",
                vals["distance_sma20_bps"], vals["realized_vol20_bps"], "1.0",
                "50000000", "5", "NONE", None))
            counts[res.primary.value] += 1
        total = sum(counts.values())
        print("  sigma=%3d bps (~daily %.1f%%): " % (sigma_bps, sigma_bps * math.sqrt(78) / 100) + ", ".join(
            "%s=%.0f%%" % (k, 100 * v / total) for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
