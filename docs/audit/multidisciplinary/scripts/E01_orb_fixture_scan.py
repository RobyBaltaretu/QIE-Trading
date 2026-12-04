#!/usr/bin/env python3
"""E01 audit script: run the exact QIE ORB decision path on a repo fixture.

Input: tests/fixtures/trader-scanner/wall5m-2026-10-19.json.gz (234 symbols,
5-minute OHLCV 09:30-10:25 ET, Yahoo chart format; consolidated tape, NOT IEX;
provenance not independently verified). One session only: illustrative, not
statistical evidence.

The script calls replay_pipeline._context (feature -> regime -> compatibility)
and strategies.orb_long exactly as replay_pipeline._one_series does, bar by bar,
with catalyst NONE and liquidity metrics that pass the regime gate. The fixture
has no SPY, so a flat synthetic benchmark is used (affects only the UPWARD_TREND
benchmark floor of -30 bps).

Run: python3 -I docs/audit/multidisciplinary/scripts/E01_orb_fixture_scan.py
"""
import collections
import datetime
import gzip
import importlib.util
import json
import os
import statistics
import types
from typing import NamedTuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "trader-scanner", "wall5m-2026-10-19.json.gz")
UTC = datetime.timezone.utc


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e01_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = {n: load("qie-research", n) for n in ("replay_pipeline", "features", "point_in_time", "regime", "strategies")}


class Bar(NamedTuple):
    symbol: str
    feed: str
    timeframe_seconds: int
    event_start: datetime.datetime
    event_end: datetime.datetime
    available_at: datetime.datetime
    open: str
    high: str
    low: str
    close: str
    volume: str
    trade_count: int
    price_basis: str


def bars_of(symbol, doc):
    try:
        res = doc["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        out = []
        for i, ts in enumerate(res["timestamp"]):
            vals = [q[k][i] for k in ("open", "high", "low", "close", "volume")]
            if any(v is None for v in vals):
                return None
            o, h, l, c, v = vals
            h, l = max(h, o, c), min(l, o, c)
            start = datetime.datetime.fromtimestamp(ts, UTC)
            out.append(Bar(symbol, "iex", 300, start, start + datetime.timedelta(minutes=5),
                           start + datetime.timedelta(minutes=5, seconds=1),
                           "%.4f" % o, "%.4f" % h, "%.4f" % l, "%.4f" % c, str(max(v, 1)), 1, "RAW"))
        return tuple(out)
    except (KeyError, TypeError, IndexError):
        return None


def main():
    data = json.load(gzip.open(FIXTURE))
    symbols = {s: bars_of(s, d) for s, d in data.items()}
    symbols = {s: b for s, b in symbols.items() if b and len(b) == 11
               and b[0].event_start.strftime("%H:%M") == "13:30"}
    opened = datetime.datetime(2026, 10, 19, 13, 30, tzinfo=UTC)
    close = datetime.datetime(2026, 10, 19, 20, 0, tzinfo=UTC)
    bench = tuple(Bar("BENCH", "iex", 300, opened + datetime.timedelta(minutes=5 * i),
                      opened + datetime.timedelta(minutes=5 * i + 5),
                      opened + datetime.timedelta(minutes=5 * i + 5, seconds=1),
                      "100", "100.01", "99.99", "100", "100000", 1, "RAW") for i in range(11))
    groups = {("BENCH", "2026-10-19"): bench}
    dataset = types.SimpleNamespace(provider="fixture", dataset_id="wall5m", feed="iex",
                                    created_at=datetime.datetime(2026, 10, 20, tzinfo=UTC),
                                    manifest_hash="f" * 64, license_label="TEST_ONLY")
    metric = M["replay_pipeline"].UniverseMetric("X", "50000000", "5", "d" * 64, opened)
    catalyst = lambda s: M["replay_pipeline"].CatalystEvidence(s, "2026-10-19", "NONE", opened, "e" * 64)
    stats = collections.Counter()
    first_reason = collections.Counter()
    regime_at_breakout = collections.Counter()
    rv_at_breakout = []
    candidates = []
    vol_profile = collections.defaultdict(list)
    for sym, bars in sorted(symbols.items()):
        tot = sum(float(b.volume) for b in bars)
        for i, b in enumerate(bars):
            vol_profile[i].append(float(b.volume) / tot)
        stats["symbols"] += 1
        oh = max(float(b.high) for b in bars[:3])
        broke = any(float(b.close) > oh for b in bars[3:])
        stats["closed_above_OR_high_by_10:25"] += broke
        got = None
        reasons_seen = []
        for idx in range(3, len(bars)):
            rows = bars[:idx + 1]
            ctx = M["replay_pipeline"]._context(
                "ORB_LONG_V1", rows, dataset, metric, catalyst(sym), "BENCH", groups, close,
                M["features"], M["point_in_time"], M["regime"], M["strategies"])
            sig = M["strategies"].orb_long(ctx)
            if float(rows[-1].close) > oh and float(rows[-2].close) <= oh:
                regime_at_breakout[(ctx.regime_primary, ctx.regime_compatibility)] += 1
                rv_at_breakout.append(float(ctx.relative_volume20))
            if sig.status.value == "CANDIDATE":
                got = (idx, sig)
                break
            reasons_seen.append(sig.reasons[0])
        if broke:
            first_reason[reasons_seen[-1] if got is None and reasons_seen else ("CANDIDATE" if got else "?")] += 1
        if got:
            idx, sig = got
            e, s, t = float(sig.entry_price), float(sig.stop_price), float(sig.target_price)
            candidates.append((sym, idx, e, (e - s) / e * 1e4, e - s))
    print("symbols with 11 complete bars:", stats["symbols"])
    print("closed above 15-min OR high by 10:25 ET:", stats["closed_above_OR_high_by_10:25"])
    print("QIE ORB_LONG_V1 CANDIDATE count:", len(candidates))
    print("last NO_TRADE reason for symbols that broke out without a candidate:", dict(first_reason))
    print("regime/compatibility on the first breakout bar:", dict(regime_at_breakout))
    if rv_at_breakout:
        print("relative_volume20 on first breakout bar: median=%.2f, share>=1.0: %.0f%%" % (
            statistics.median(rv_at_breakout), 100 * sum(v >= 1 for v in rv_at_breakout) / len(rv_at_breakout)))
    print("mean share of 09:30-10:25 volume by bar index:",
          ["%d:%.3f" % (i, statistics.mean(v)) for i, v in sorted(vol_profile.items())])
    if candidates:
        risk_bps = [c[3] for c in candidates]
        print("candidate risk (entry-stop) in bps: min=%.0f median=%.0f max=%.0f" % (
            min(risk_bps), statistics.median(risk_bps), max(risk_bps)))
        cheap = [c for c in candidates if c[2] <= 50]
        print("candidates with price <= 50 USD:", len(cheap))
        print("cost per trade in R, pipeline model (~6.03 bps round trip) vs tick-floor model:")
        for sym, idx, e, rb, risk_usd in sorted(candidates, key=lambda c: c[2])[:15]:
            pipe = 6.03 / rb
            # tick floor: one-cent spread paid in full round trip (half each side) + 2 bps slippage each side
            # + USD 0.02 regulatory rounding per 1-share round trip (to be verified, see report)
            real = (0.01 + 2 * 2e-4 * e + 0.02) / risk_usd
            print("  %-5s bar=%d price=%7.2f risk=%5.0f bps (%.3f USD) cost_R pipeline=%.3f tick+fees(1 share)=%.3f" % (
                sym, idx, e, rb, risk_usd, pipe, real))


if __name__ == "__main__":
    main()
