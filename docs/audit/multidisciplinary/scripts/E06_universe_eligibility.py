#!/usr/bin/env python3
"""E06 - Elegibilidad 200 EUR / acción entera / 50 EUR por símbolo / 1 EUR de riesgo.

Usa la función de sizing REAL del repo (qie-research/sizing.py, fractional_precision=0 como
paper_orchestrator.prepare) sobre una rejilla de precios y distancias de stop. No usa datos de
mercado: las distancias de stop por estrategia son ESCENARIOS declarados, no observaciones.
Uso: python3 -I E06_universe_eligibility.py
"""
import datetime
import importlib.util
import json
import os
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
TMP = "/tmp/qie-audit-E06"
os.makedirs(TMP, exist_ok=True)
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def load(d, n):
    spec = importlib.util.spec_from_file_location("e06u_" + n, os.path.join(ROOT, d, n + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sizing = load("qie-research", "sizing")
policy = load("qie-research", "policy")
pit = load("qie-research", "point_in_time")
RISK = policy.DEFAULT_POLICY.risk


def size(price, stop_pct, fx):
    entry = Decimal(str(price))
    stop = (entry * (Decimal(1) - Decimal(str(stop_pct)))).quantize(Decimal("0.01"))
    if stop >= entry:
        stop = entry - Decimal("0.01")
    req = sizing.SizingRequest(sizing.SIZING_SCHEMA, "u", sizing.RESEARCH_ONLY, "X", "S", "LONG", NOW,
                               str(entry), str(stop), 0, 0, 0, 0, 0, 0, 0, 0, False)
    f = pit.FxRate("qie.fx-rate.v1", "USD", "EUR", NOW - datetime.timedelta(days=1),
                   NOW - datetime.timedelta(hours=1), str(fx), "a" * 64)
    d = sizing.size_long(req, RISK, f, fractional_precision=0)
    return d


def main():
    out = {"fx_scenarios": {}, "strategy_cost_to_risk": []}
    prices = [5, 8, 10, 15, 20, 30, 40, 50, 55, 58, 60, 80, 120, 300, 600]
    stops = [0.001, 0.002, 0.003, 0.005, 0.01, 0.02, 0.03, 0.05]
    for fx in (0.85, 0.90, 0.95):
        cap_price = 50 / fx
        cap_stop_usd = 1 / fx
        rows = []
        print("\nFX USD->EUR=%.2f : precio máx. 1 acción = %.2f USD ; distancia de stop máx. (1 acción) = %.3f USD"
              % (fx, cap_price, cap_stop_usd))
        print("precio  " + " ".join("s=%5.1f%%" % (s * 100) for s in stops))
        for p in prices:
            cells = []
            for s in stops:
                d = size(p, s, fx)
                q = int(d.quantity)
                cells.append("%2d/%4s" % (q, d.risk_minor if q else "-"))
                rows.append({"price": p, "stop_pct": s, "qty": q, "risk_minor": d.risk_minor,
                             "binding": d.binding_limit, "outcome": d.outcome.value})
            print("%6s  %s" % (p, " ".join("%8s" % c for c in cells)))
        out["fx_scenarios"][str(fx)] = {"max_price_usd": round(cap_price, 2),
                                        "max_stop_usd_one_share": round(cap_stop_usd, 3), "grid": rows}
    print("\n(celda = acciones/ riesgo en céntimos EUR; '-' = NO_TRADE)")
    # coste en R independiente del capital: coste_ida_vuelta_bps / distancia_stop_bps
    print("\nCoste total en R = C_bps / stop_bps (independiente del capital):")
    scen = {"ORB (stop = punto medio del rango 15 min)": (40, 100),
            "VWAP pullback (stop = min(low, vwap-ATR/2), barras 1 min)": (10, 40),
            "Mean reversion (stop = low - 0,25 ATR)": (8, 30)}
    for name, (lo, hi) in scen.items():
        for c in (5, 10, 20):
            out["strategy_cost_to_risk"].append({"strategy": name, "stop_bps_range": [lo, hi], "cost_bps": c,
                                                 "cost_R_range": [round(c / hi, 2), round(c / lo, 2)]})
            print("  %-58s stop %3d-%3d bps, coste %2d bps -> %.2f-%.2f R" % (name, lo, hi, c, c / hi, c / lo))
    with open(os.path.join(TMP, "E06_universe_eligibility.json"), "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
