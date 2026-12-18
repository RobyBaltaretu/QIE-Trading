#!/usr/bin/env python3
"""E02 audit script: legacy entry/exit rules and QIE universe/sizing feasibility.

Read-only, synthetic data only. Checks:
  F. trader-entry `level` setup on a gap-through: "triggered" at the first allowed bar
     although the level was crossed overnight (no breakout happened in session).
  G. trader-entry keeps "triggered" all day after the price falls back under the level
     (no invalidation / no signal TTL in entry.json).
  H. trader-exit accepts a stop of 3 ticks on a $50 stock (0.05 % floor) and only
     warns on an entry.json from another day.
  I. QIE universe.select ranks by dollar volume with no maximum price, so a top-25
     universe of liquid large caps is mostly untradable with 1 whole share under the
     legacy EUR 50 symbol cap. This probe now applies ADR-0006 and the USD ceiling.

Usage: python3 docs/audit/multidisciplinary/scripts/E02_legacy_and_universe_rules.py
"""

import datetime
import importlib.util
import json
import os
import types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
UTC = datetime.timezone.utc


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e02_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


entry = load("trader-entry", "entry")
exitp = load("trader-exit", "exit")
universe = load("qie-research", "universe")
sizing = load("qie-research", "sizing")
policy = load("qie-research", "policy")
pit = load("qie-research", "point_in_time")

OPEN_TS = int(datetime.datetime(2026, 10, 19, 13, 30, tzinfo=UTC).timestamp())


def chart(closes, prev_close):
    bars = []
    for i, c in enumerate(closes):
        bars.append({"t": OPEN_TS + 300 * i, "o": c, "h": c + 0.05, "l": c - 0.05, "c": c, "v": 10000})
    return {"symbol": "TEST", "meta": {}, "bars": bars, "prev_close": prev_close, "data_time": None}


def now_et(hh, mm):
    return entry.eastern_to_utc(datetime.datetime(2026, 10, 19, hh, mm))


def check_f():
    # previous close 19.00, 20-day level 20.00, opens at 21.00 (gap through the level), drifts down
    closes = [21.0 - 0.02 * i for i in range(30)]
    res = entry.evaluate(chart(closes, 19.0), now_et(10, 0), setup="level", level=20.0)
    t = res.get("trigger") or {}
    return {"status": res["status"], "trigger_time": t.get("time"), "trigger_price": t.get("price"),
            "pct_over_level": t.get("pct_over"), "prev_close": res.get("prev_close"),
            "note": "level was crossed by the overnight gap; first allowed bar is reported as the breakout"}


def check_g():
    closes = [20.0, 20.1, 19.95, 20.4] + [20.4 - 0.05 * i for i in range(1, 60)]   # breaks at 9:45 bar, then fades
    res = entry.evaluate(chart(closes, 19.9), now_et(14, 0), setup="orb")
    doc = entry.entry_doc(res, now_et(14, 0))
    return {"status_at_1400": res["status"], "trigger_time": (res.get("trigger") or {}).get("time"),
            "trigger_price": (res.get("trigger") or {}).get("price"), "last_close": (res.get("last") or {}).get("close"),
            "opening_range_low": (res.get("opening_range") or {}).get("low"),
            "minutes_since": res.get("minutes_since"), "entry_json_status": doc["status"],
            "entry_json_has_expiry_field": any(k in doc for k in ("expires_at", "valid_until", "ttl")),
            "note": "entry.json says triggered although price is below the range low (setup invalidated)"}


def check_h():
    ok = exitp.compute(50.00, "price", exitp.D("49.97"), "r", exitp.D("2"))
    try:
        exitp.compute(50.00, "price", exitp.D("49.98"), "r", exitp.D("2"))
        refused = False
    except exitp.PlanError:
        refused = True
    args = types.SimpleNamespace(symbol=None, from_path=None, side="buy", entry=None, setup=None,
                                 date=None, time=None, entry_bar=None, interval=None, or_high=None,
                                 or_low=None, or_minutes=15, stop=None, target=None, flat_by=None,
                                 config="/nonexistent", offline=None, now=None)
    path = "/tmp/qie-audit-E02/stale_entry.json"
    os.makedirs("/tmp/qie-audit-E02", exist_ok=True)
    with open(path, "w") as fh:
        json.dump({"symbol": "TEST", "side": "buy", "status": "triggered", "setup": "orb", "date": "2026-10-16",
                   "time": "10:15 AM", "bar_index": 8, "price": 20.4, "interval": "5m",
                   "opening_range": {"high": 20.3, "low": 19.9, "minutes": 15}}, fh)
    args.from_path = path
    plan, warnings = exitp.build_plan(args, now_et(10, 30))
    return {"stop_3_ticks_on_50_accepted": str(ok["risk"]), "stop_2_ticks_refused": refused,
            "stale_entry_plan_built": plan["date"], "stale_entry_warnings": warnings}


def check_i():
    names = [("NVDA", 180, 3.0e10), ("TSLA", 400, 2.5e10), ("AAPL", 230, 1.2e10), ("SPY", 600, 3.5e10),
             ("QQQ", 520, 2.0e10), ("MSFT", 480, 1.0e10), ("AMZN", 220, 9.0e9), ("META", 700, 8.0e9),
             ("AMD", 160, 7.0e9), ("AVGO", 300, 6.0e9), ("GOOGL", 250, 5.0e9), ("NFLX", 1100, 4.0e9),
             ("IWM", 240, 4.0e9), ("PLTR", 170, 6.5e9), ("COIN", 300, 3.0e9), ("MSTR", 350, 3.0e9),
             ("JPM", 300, 2.5e9), ("LLY", 800, 2.5e9), ("UNH", 330, 2.0e9), ("V", 340, 1.5e9),
             ("XOM", 115, 1.5e9), ("BAC", 50, 1.4e9), ("INTC", 38, 1.8e9), ("F", 12, 6.0e8),
             ("SOFI", 27, 9.0e8), ("T", 27, 5.0e8), ("PFE", 25, 6.0e8), ("XLF", 52, 1.2e9),
             ("NIO", 6, 4.0e8), ("HOOD", 120, 2.2e9)]
    assets, liq = [], []
    for sym, px, dv in names:
        assets.append(universe.AssetEvidence(sym, "us_equity", "NASDAQ", True, True, True, True, False, "X", "a" * 64))
        liq.append(universe.LiquidityEvidence(sym, 120, str(px), str(dv), "2", "b" * 64))
    snap = universe.select(assets, liq, policy.DEFAULT_POLICY.universe, datetime.datetime(2026, 12, 1, tzinfo=UTC))
    usd_per_eur = 1.16
    cap = min(float(sizing.MAX_USD_NOTIONAL_PER_SYMBOL), policy.SYMBOL_MINOR / 100 * usd_per_eur)
    px = {s: p for s, p, _ in names}
    selected = list(snap.symbols)
    fx = pit.FxRate(pit.FX_SCHEMA, "USD", "EUR", datetime.datetime(2026, 11, 30, tzinfo=UTC),
                    datetime.datetime(2026, 11, 30, 16, tzinfo=UTC), str(round(1 / usd_per_eur, 6)), "c" * 64)
    def size(sym, price, stop):
        req = sizing.SizingRequest(sizing.SIZING_SCHEMA, "r-" + sym, sizing.RESEARCH_ONLY, sym, "X", "LONG",
                                   datetime.datetime(2026, 12, 1, 15, tzinfo=UTC), str(price), str(stop),
                                   0, 0, 0, 0, 0, 0, 0, 0, False)
        d = sizing.size_long(req, policy.DEFAULT_POLICY.risk, fx, fractional_precision=0, minimum_notional_usd="1")
        return {"outcome": getattr(d.outcome, "value", d.outcome), "reason": getattr(d.reason, "value", d.reason),
                "quantity": str(d.quantity)}
    return {"selected_count": len(selected), "above_cap_count": sum(px[s] > cap for s in selected), "selected": selected,
            "selected_priced_above_1share_cap": [s for s in selected if px[s] > cap],
            "cap_usd": cap,
            "sizing_AAPL_230_stop_229": size("AAPL", 230, 229),
            "sizing_F_12_stop_11.80": size("F", 12, "11.80"),
            "sizing_XLF_52_stop_50.70": size("XLF", 52, "50.70"),
            "note": "synthetic dollar volumes; real Alpaca/IEX evidence not used"}


def main():
    print(json.dumps({"F_level_gap_through": check_f(), "G_triggered_never_invalidated": check_g(),
                      "H_exit_floor_and_stale_entry": check_h(), "I_universe_vs_1share_cap": check_i()},
                     indent=2, default=str))


if __name__ == "__main__":
    main()
