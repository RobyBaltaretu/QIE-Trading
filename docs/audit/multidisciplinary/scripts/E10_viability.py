#!/usr/bin/env python3
"""E10 audit script: affordability reproduction + economic/statistical viability model.

Read-only: imports repo modules (like tests/_load.py), synthetic inputs only,
no network, no credentials, no writes outside /tmp/qie-audit-E10.
Usage: python3 -I docs/audit/multidisciplinary/scripts/E10_viability.py
"""
import datetime, importlib.util, json, math, os, sys
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def load(folder, name):
    spec = importlib.util.spec_from_file_location("e10_" + name, os.path.join(ROOT, folder, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


backtest = load("qie-research", "backtest")
pit = load("qie-research", "point_in_time")
recommendation = load("qie-paper", "recommendation")
UTC = datetime.timezone.utc
BASE = datetime.datetime(2026, 10, 19, 14, 30, tzinfo=UTC)


def bar(i, price):
    s = BASE + datetime.timedelta(minutes=5 * i)
    return pit.MarketBar(symbol="X", venue="CONSOLIDATED", feed="iex", timeframe_seconds=300,
                         event_start=s, event_end=s + datetime.timedelta(minutes=5),
                         available_at=s + datetime.timedelta(minutes=5, seconds=1),
                         open=price, high=price * 1.004, low=price * 0.998, close=price * 1.001,
                         volume=10000.0, trade_count=500, price_basis="RAW",
                         corporate_action_version="ca-v1")


def replay_at(price):
    bars = tuple(bar(i, price) for i in range(6))
    ds = backtest.build_replay_dataset("e10", bars, BASE + datetime.timedelta(hours=1), "c" * 64, "d" * 64)
    plan = backtest.TradePlan(backtest.PLAN_SCHEMA, "sig", "RESEARCH_ONLY", "X", "LONG",
                              BASE + datetime.timedelta(minutes=5), BASE + datetime.timedelta(minutes=25),
                              str(round(price * 0.99, 4)), str(round(price * 1.02, 4)), "1", "50", "d" * 64)
    # Exactly the cost model and assumptions hard-coded in qie-research/replay_pipeline.py:207-208
    r = backtest.simulate_trade(plan, ds, backtest.CostModel("0", "1", "2", "0.03", "0"),
                                backtest.ExecutionAssumptions(1, 0, "1"))
    return r.outcome.value, getattr(r, "reason", None) and r.reason.value, str(r.quantity)


def card_at(price, fx_eur_per_usd):
    now = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)
    from decimal import Decimal
    risk_minor, notional_minor = recommendation._sizing.paper_amounts(
        Decimal(str(price)), Decimal(str(round(price * 0.99, 4))), str(fx_eur_per_usd))
    item = recommendation.RecommendationInput(
        recommendation_id="e10", strategy_id="ORB_LONG_V1", symbol="X", side="LONG", decision_at=now,
        expires_at=now + datetime.timedelta(minutes=5), entry_price=str(price),
        stop_price=str(round(price * 0.99, 4)), target_price=str(round(price * 1.02, 4)), quantity="1",
        risk_minor=max(1, risk_minor), notional_minor=notional_minor, signal_status="CANDIDATE",
        signal_hash="a" * 64, certification_outcome="QUANT_GATE_PASS", certification_hash="b" * 64,
        effective_trades=320, ci_lower_net_r="0.03", profit_factor="1.4", maximum_drawdown_r="5",
        cost_stress_passed=True, regime="UPWARD_TREND", regime_hash="c" * 64,
        market_snapshot_hash="d" * 64, feature_vector_hash="e" * 64, risk_verdict="PASS_RESEARCH",
        risk_decision_hash="f" * 64, sizing_hash="1" * 64, reservation_id="r", data_fresh=True,
        session_open=True, paper_program_authorized=True, paper_authorization_hash="2" * 64, eur_per_usd=str(fx_eur_per_usd), fx_source_hash="d" * 64)
    c = recommendation.build_card(item, now)
    return c.status.value, list(c.reasons)


out = {"A_affordability": {}, "B_scenarios": [], "C_sample_size": {}, "D_time_to_300": {}}
FX = 0.862  # EUR per USD (~1.16 USD/EUR), scenario value, sensitivity below
for p in (10, 40, 50, 57, 60, 100, 200, 600):
    out["A_affordability"][str(p)] = {"replay": replay_at(float(p)), "card": card_at(p, FX)}
out["A_max_price_usd_symbol_cap_50eur"] = {str(u): round(50 * u, 2) for u in (1.05, 1.10, 1.16, 1.20)}

# B: economics per capital scenario (limits scaled proportionally to the approved 200 EUR policy)
TAF, SEC = 0.000166, 20.60e-6        # FINRA TAF per share (sells), SEC Sec.31 per $ (sells)
def fees_usd(shares, price):          # Alpaca rounds total fees up to the cent
    sell = shares * TAF + shares * price * SEC
    return math.ceil(sell * 100 - 1e-9) / 100 + 0.01  # +0.01 conservative for CAT rounding on buy/sell
for cap in (200, 500, 1000, 5000, 10000):
    row = {"capital_eur": cap, "risk_per_trade_eur": cap * 0.005, "symbol_cap_eur": cap * 0.25,
           "max_whole_share_price_usd": round(cap * 0.25 / FX, 2), "cases": []}
    for price, stop_pct in ((40, 0.01), (150, 0.01), (600, 0.008)):
        risk_share_eur = price * stop_pct * FX
        by_risk = math.floor(row["risk_per_trade_eur"] / risk_share_eur)
        by_cap = math.floor(row["symbol_cap_eur"] / (price * FX))
        q = max(0, min(by_risk, by_cap))
        if q == 0:
            row["cases"].append({"price_usd": price, "shares": 0, "status": "NO_TRADE (unaffordable)"})
            continue
        spread = q * 0.02                       # 1 cent half-spread each side
        slip = q * price * 2 * 2e-4             # 2 bps per side (pipeline default)
        fee = fees_usd(q, price)
        cost_usd = spread + slip + fee
        risk_usd = q * price * stop_pct
        cost_r = cost_usd / risk_usd
        row["cases"].append({"price_usd": price, "stop_pct": stop_pct, "shares": q,
                             "risk_eur": round(q * risk_share_eur, 3),
                             "risk_budget_used_pct": round(100 * q * risk_share_eur / row["risk_per_trade_eur"], 1),
                             "cost_rt_usd": round(cost_usd, 3), "cost_in_R": round(cost_r, 3),
                             "fees_share_of_cost_pct": round(100 * fee / cost_usd, 1),
                             "eur_per_trade_if_net_0.05R": round(0.05 * q * risk_share_eur, 3),
                             "eur_per_year_0.05R_126_trades": round(0.05 * q * risk_share_eur * 126, 2)})
    out["B_scenarios"].append(row)

# C: trades needed so that a one-sided 95% lower bound of mean R is > 0
for sigma in (1.0, 1.2, 1.5):
    for mu in (0.05, 0.10, 0.20):
        n50 = math.ceil((1.645 * sigma / mu) ** 2)
        n80 = math.ceil(((1.645 + 0.8416) * sigma / mu) ** 2)
        out["C_sample_size"]["sigma=%s,mu=%s" % (sigma, mu)] = {"n_50pct_power": n50, "n_80pct_power": n80}
out["C_halfwidth_95_onesided_R_at_n"] = {str(n): round(1.645 * 1.2 / math.sqrt(n), 3) for n in (60, 180, 300, 1000)}

# D: sessions to reach 300 completed trades (replay_pipeline keeps <=1 candidate per session per strategy)
for rate in (0.1, 0.25, 0.5, 1.0):
    s = math.ceil(300 / rate)
    out["D_time_to_300"]["trades_per_session=%s" % rate] = {"sessions": s, "years_252": round(s / 252, 1)}

os.makedirs("/tmp/qie-audit-E10", exist_ok=True)
with open("/tmp/qie-audit-E10/E10_viability.json", "w") as f:
    json.dump(out, f, indent=1)
print(json.dumps(out, indent=1))
