#!/usr/bin/env python3
"""E06 - Monte Carlo de rachas y ruina bajo los límites de QIE (sintético, sin datos de mercado).

Modelo por operación (en múltiplos de R, R = riesgo planificado en EUR):
  ganancia: +target_r*R - coste ; pérdida normal: -(1+slip)*R - coste ;
  cola (gap/halt/fallo de stop) con prob q: -(k)*R - coste, k ~ Uniform(kmin,kmax).
p (acierto) se calibra para que la expectativa neta sea E. Se aplican stops diario (3 EUR)
y semanal (6 EUR) sobre P&L realizado, 2 operaciones/día máx., 5 sesiones/semana.
Mide P(drawdown desde máximo >= 10 EUR) y P(>= 20 EUR) dentro de N operaciones intentadas.
Uso: python3 -I E06_ruin_simulation.py [--sims 20000] [--seed 6]
"""
import argparse
import json
import os
import numpy as np

TMP = "/tmp/qie-audit-E06"
os.makedirs(TMP, exist_ok=True)


def simulate(E, R_eur, n_trades, sims, rng, target_r=1.5, slip=0.10, cost_r=0.10,
             q=0.01, kmin=2.0, kmax=6.0, per_day=2, daily=3.0, weekly=6.0):
    win = target_r - cost_r
    loss_normal = -(1 + slip) - cost_r
    tail_mean = -(kmin + kmax) / 2 - cost_r
    # E = p*win + (1-p-q)*loss_normal + q*tail_mean  -> p
    p = (E - loss_normal - q * (tail_mean - loss_normal)) / (win - loss_normal)
    if not 0 < p < 1 - q:
        return None
    equity = np.zeros(sims)
    hwm = np.zeros(sims)
    maxdd = np.zeros(sims)
    hit10 = np.zeros(sims, bool)
    hit20 = np.zeros(sims, bool)
    done = np.zeros(sims, int)
    day_pnl = np.zeros(sims)
    week_pnl = np.zeros(sims)
    day_count = np.zeros(sims, int)
    sessions = 0
    while done.min() < n_trades and sessions < 20000:
        sessions += 1
        day_pnl[:] = 0
        if sessions % 5 == 1:
            week_pnl[:] = 0
        for _ in range(per_day):
            active = (done < n_trades) & (day_pnl > -daily) & (week_pnl > -weekly) & ~hit20
            if not active.any():
                break
            u = rng.random(sims)
            k = rng.uniform(kmin, kmax, sims)
            r = np.where(u < p, win, np.where(u < p + q, -k - cost_r, loss_normal)) * R_eur
            r = np.where(active, r, 0.0)
            equity += r
            day_pnl += r
            week_pnl += r
            done += active
            hwm = np.maximum(hwm, equity)
            dd = hwm - equity
            maxdd = np.maximum(maxdd, dd)
            hit10 |= dd >= 10
            hit20 |= dd >= 20
        # sims que ya no pueden operar (hard stop) cuentan como terminadas
        done = np.where(hit20, n_trades, done)
    return {"E_R": E, "R_eur": R_eur, "n_trades": n_trades, "p_win": round(float(p), 4),
            "P_dd_ge_10": round(float(hit10.mean()), 4), "P_dd_ge_20": round(float(hit20.mean()), 4),
            "median_final_eur": round(float(np.median(equity)), 2),
            "p5_final_eur": round(float(np.percentile(equity, 5)), 2),
            "median_sessions": sessions}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sims", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=6)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    rows = []
    for R in (1.0, 0.5, 0.25):
        for E in (-0.20, -0.10, -0.05, 0.0, 0.05, 0.10, 0.20):
            for n in (300, 600):
                res = simulate(E, R, n, a.sims, rng)
                if res:
                    rows.append(res)
    # sensibilidad a cola (gap/halt) con R=1, E=0
    tail = []
    for q, kmin, kmax in ((0.0, 2, 2), (0.01, 2, 6), (0.02, 3, 10), (0.05, 3, 10)):
        res = simulate(0.0, 1.0, 300, a.sims, rng, q=q, kmin=kmin, kmax=kmax)
        res.update({"q": q, "k_range": [kmin, kmax]})
        tail.append(res)
    out = {"model": "ver docstring", "sims": a.sims, "seed": a.seed, "grid": rows, "tail_sensitivity": tail}
    with open(os.path.join(TMP, "E06_ruin_simulation.json"), "w") as f:
        json.dump(out, f, indent=2)
    print("%-6s %-5s %-4s %-6s %-8s %-8s %-9s %-7s" % ("E(R)", "R", "N", "p", "P(DD10)", "P(DD20)", "medFinal", "p5"))
    for r in rows:
        print("%-6s %-5s %-4s %-6s %-8s %-8s %-9s %-7s" % (r["E_R"], r["R_eur"], r["n_trades"], r["p_win"],
              r["P_dd_ge_10"], r["P_dd_ge_20"], r["median_final_eur"], r["p5_final_eur"]))
    print("\nSensibilidad a cola (R=1, E=0, N=300):")
    for t in tail:
        print("q=%s k=%s P(DD10)=%s P(DD20)=%s" % (t["q"], t["k_range"], t["P_dd_ge_10"], t["P_dd_ge_20"]))
    # pérdida máxima por evento sobre una posición de 50 EUR (límite por símbolo)
    print("\nPérdida por gap sobre 50 EUR nocional (1 posición):")
    for g in (0.01, 0.02, 0.05, 0.10, 0.20, 0.40):
        print("  gap %4.0f%% -> %5.2f EUR = %4.1f x riesgo planificado de 1 EUR" % (g * 100, 50 * g, 50 * g))


if __name__ == "__main__":
    main()
