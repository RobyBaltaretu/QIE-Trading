#!/usr/bin/env python3
"""E02 audit script: ORB stop geometry on the real 2026-10-19 Yahoo 5-minute "wall".

Read-only. Uses tests/fixtures/trader-scanner/wall5m-2026-10-19.json.gz (234 real
Yahoo 5-minute charts, 9:30 to ~10:15 ET) and the repo's own scanner parser.
It does NOT measure profitability (one morning, no exits): it measures the
operational geometry a trader faces when following an ORB signal under the QIE
paper v1 constraints (1 whole share, risk <= EUR 1, symbol notional <= EUR 50).

Usage: python3 docs/audit/multidisciplinary/scripts/E02_orb_wall_stop_vs_atr.py [USD_PER_EUR]
"""

import datetime
import importlib.util
import json
import os
import statistics
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
FIX = os.path.join(ROOT, "tests", "fixtures", "trader-scanner", "wall5m-2026-10-19.json.gz")


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e02_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pct(values, q):
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def main():
    usd_per_eur = float(sys.argv[1]) if len(sys.argv) > 1 else 1.16
    max_price = 50.0 * usd_per_eur          # EUR 50 symbol cap, 1 share
    max_risk = 1.0 * usd_per_eur            # EUR 1 risk, 1 share
    scan = load("trader-scanner", "scan")
    data, errors = scan.load_offline(FIX)
    day = datetime.date(2026, 10, 19)
    cutoff = datetime.datetime(2026, 10, 19, 10, 15)
    rows = []
    for sym, series in sorted(data.items()):
        bars = scan.session_bars(series, day, cutoff)
        if not scan.usable(bars, day, cutoff, 3):
            continue
        if any(b["h"] is None or b["l"] is None for b in bars):
            continue
        meta = series.get("meta") or {}
        prev = meta.get("previousClose") or meta.get("chartPreviousClose")
        o = series["o"][0] if series.get("o") else None
        rng = bars[:3]
        oh, ol = max(b["h"] for b in rng), min(b["l"] for b in rng)
        trs, pc = [], None
        for b in bars:
            tr = b["h"] - b["l"]
            if pc is not None:
                tr = max(tr, abs(b["h"] - pc), abs(b["l"] - pc))
            trs.append(tr)
            pc = b["c"]
        atr = sum(trs) / len(trs)
        hit = scan.orb_hit(bars, 3)
        entry = hit["price"] if hit else oh
        stop = (oh + ol) / 2.0
        dist = entry - stop
        # QIE ORB "relative_volume20" for the breakout bar = vol / mean(prev 3 bars)
        rvol4 = None
        if hit:
            k = hit["bar_index"]
            prev3 = [b["v"] for b in bars[k - 3:k]]
            rvol4 = bars[k]["v"] / (sum(prev3) / 3.0) if sum(prev3) else None
        rows.append({
            "symbol": sym, "price": bars[-1]["c"], "prev_close": prev,
            "gap_pct": (100.0 * (o / prev - 1)) if (o and prev) else None,
            "or_range_pct": 100.0 * (oh - ol) / oh, "atr5": atr, "hit": bool(hit),
            "hit_bar": hit["bar_index"] if hit else None, "entry": entry, "stop": stop,
            "dist": dist, "dist_atr": dist / atr if atr else None,
            "dist_pct": 100.0 * dist / entry, "dist_ticks": dist / 0.01, "rvol4": rvol4,
            "fits_notional": bars[-1]["c"] <= max_price, "fits_risk": dist <= max_risk,
        })
    hits = [r for r in rows if r["hit"]]
    p5 = [r for r in rows if r["price"] >= 5]
    hits5 = [r for r in hits if r["price"] >= 5]
    feasible = [r for r in hits5 if r["fits_notional"] and r["fits_risk"]]
    out = {
        "fixture": os.path.relpath(FIX, ROOT), "usd_per_eur_assumed": usd_per_eur,
        "max_price_usd_for_1_share": round(max_price, 2), "max_stop_distance_usd": round(max_risk, 2),
        "usable_charts": len(rows), "usable_price_ge_5": len(p5),
        "orb_hits_by_1015_price_ge_5": len(hits5),
        "hit_share_of_usable_ge_5": round(len(hits5) / len(p5), 3) if p5 else None,
        "price_ge_5_and_le_cap": sum(1 for r in p5 if r["fits_notional"]),
        "hits_feasible_under_paper_v1": len(feasible),
        "hits_feasible_symbols": [r["symbol"] for r in feasible],
        "hits_blocked_by_notional_cap": sum(1 for r in hits5 if not r["fits_notional"]),
        "stop_dist_over_atr5_hits": {q: round(pct([r["dist_atr"] for r in hits5], v), 2)
                                     for q, v in (("p10", .1), ("p50", .5), ("p90", .9))},
        "stop_dist_pct_hits": {q: round(pct([r["dist_pct"] for r in hits5], v), 3)
                               for q, v in (("p10", .1), ("p50", .5), ("p90", .9))},
        "stop_dist_ticks_feasible": {q: round(pct([r["dist_ticks"] for r in feasible], v), 1)
                                     for q, v in (("p10", .1), ("p50", .5), ("p90", .9))} if feasible else None,
        "round_trip_cost_in_R_feasible_2c": ({q: round(pct([0.02 / r["dist"] for r in feasible], v), 3)
                                              for q, v in (("p10", .1), ("p50", .5), ("p90", .9))}
                                             if feasible else None),
        "round_trip_cost_in_R_feasible_4c": ({q: round(pct([0.04 / r["dist"] for r in feasible], v), 3)
                                              for q, v in (("p10", .1), ("p50", .5), ("p90", .9))}
                                             if feasible else None),
        "risk_eur_used_per_trade_feasible_median": (round(statistics.median(r["dist"] for r in feasible)
                                                         / usd_per_eur, 3) if feasible else None),
        "abs_gap_pct_hits": {q: round(pct([abs(r["gap_pct"]) for r in hits5 if r["gap_pct"] is not None], v), 2)
                             for q, v in (("p50", .5), ("p90", .9), ("max", 1.0))},
        "hits_with_abs_gap_over_2pct": sum(1 for r in hits5 if r["gap_pct"] is not None and abs(r["gap_pct"]) > 2),
        "hit_bar_index_counts": {str(k): sum(1 for r in hits5 if r["hit_bar"] == k)
                                 for k in sorted({r["hit_bar"] for r in hits5})},
        "qie_rvol4_hits": {q: round(pct([r["rvol4"] for r in hits5 if r["rvol4"]], v), 2)
                           for q, v in (("p10", .1), ("p50", .5), ("p90", .9))},
        "hits_rvol4_below_1": sum(1 for r in hits5 if r["rvol4"] is not None and r["rvol4"] < 1.0),
        "feasible_detail": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}
                            for r in feasible],
    }
    print(json.dumps(out, indent=2))
    os.makedirs("/tmp/qie-audit-E02", exist_ok=True)
    with open("/tmp/qie-audit-E02/orb_wall_rows.json", "w") as fh:
        json.dump(rows, fh, indent=1)


if __name__ == "__main__":
    main()
