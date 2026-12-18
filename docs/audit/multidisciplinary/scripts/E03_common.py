#!/usr/bin/env python3
"""E03 audit helpers: load QIE research modules read-only and run the real
walk-forward -> quant_metrics -> bootstrap -> certification -> registry chain.

Nothing in the repository is modified. Registries are in-memory SQLite.
"""

import datetime
import hashlib
import importlib.util
import math
import os
import random
import sqlite3
import sys

try:
    import numpy as np
except ImportError:
    np = None

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
UTC = datetime.timezone.utc


def load(folder, name):
    path = os.path.join(ROOT, folder, name + ".py")
    spec = importlib.util.spec_from_file_location("e03_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = {name: load("qie-research", name) for name in (
    "validation", "experiment_registry", "quant_metrics", "bootstrap",
    "certification", "quant_orchestrator", "backtest", "point_in_time")}

HASH = "e" * 64


def trading_sessions(count, start=datetime.date(2022, 1, 3)):
    days, day = [], start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += datetime.timedelta(days=1)
    return tuple(days)


def outcomes_from(values_by_session, strategy_id="S", cost_r=None):
    """values_by_session: list of (date, net_r float or None)."""
    out = []
    for day, value in values_by_session:
        if value is None:
            continue
        out.append(M["bootstrap"].TradeOutcome(
            day.isoformat(),
            datetime.datetime(day.year, day.month, day.day, 21, tzinfo=UTC),
            strategy_id, "ALL", "%.6f" % value,
            hashlib.sha256(("%s%s" % (day, value)).encode()).hexdigest(),
            **({"realized_cost_r": cost_r} if "realized_cost_r" in M["bootstrap"].TradeOutcome._fields else {})))
    return tuple(out)


def run_real(sessions, base, neighbors, strategy_id="S", hypothesis_index=1, cost_r=None):
    """base/neighbors: arrays (len(sessions)) of net R with NaN = no trade."""
    series = M["quant_metrics"].EvaluationSeries(
        strategy_id, "ALL",
        outcomes_from([(d, None if math.isnan(v) else float(v)) for d, v in zip(sessions, base)], strategy_id, cost_r),
        tuple(M["quant_metrics"].VariantSeries(
            "neighbor-%d" % (i + 1), hashlib.sha256(b"n%d" % i).hexdigest(),
            outcomes_from([(d, None if math.isnan(v) else float(v)) for d, v in zip(sessions, nb)], strategy_id, cost_r))
            for i, nb in enumerate(neighbors)))
    spec = M["quant_orchestrator"].QuantRunSpec(
        "exp-%s-%d" % (strategy_id, hypothesis_index), strategy_id, "1.0.0", hypothesis_index,
        sessions, HASH, HASH, HASH)
    conn = M["experiment_registry"].connect(":memory:")
    now = datetime.datetime(sessions[-1].year, sessions[-1].month, sessions[-1].day, 23, tzinfo=UTC)
    try:
        result = M["quant_orchestrator"].run(spec, series, conn, now, M)
    finally:
        conn.close()
    return result


# ---------------------------------------------------------------- exact fast replica

_PLAN_CACHE = {}


def plan_indices(n_sessions):
    """Index ranges of fold test windows and holdout, from the REAL validation module."""
    if n_sessions not in _PLAN_CACHE:
        sessions = trading_sessions(n_sessions)
        plan = M["validation"].build_walk_forward_plan(
            sessions, M["validation"].DEFAULT_SPEC, datetime.datetime(2030, 1, 1, tzinfo=UTC))
        pos = {d: i for i, d in enumerate(sessions)}
        folds = [np.array([pos[d] for d in f.test]) for f in plan.folds]
        hold = np.array([pos[d] for d in plan.holdout])
        _PLAN_CACHE[n_sessions] = (folds, hold)
    return _PLAN_CACHE[n_sessions]


def _boot_ci(values, spec):
    """Same algorithm and same Python RNG stream as bootstrap.block_bootstrap."""
    n = len(values)
    L = spec.block_length
    stressed = values - float(spec.extra_cost_r)
    rng = random.Random(spec.seed)
    blocks = -(-n // L)
    csum = np.concatenate([[0.0], np.cumsum(stressed)])
    means = np.empty(spec.resamples)
    hi = n - L + 1
    for r in range(spec.resamples):
        starts = [rng.randrange(0, hi) for _ in range(blocks)]
        total, taken = 0.0, 0
        for s in starts:
            take = min(L, n - taken)
            total += csum[s + take] - csum[s]
            taken += take
        means[r] = total / n
    means.sort()
    conf = float(spec.confidence_level)
    tail = (1 - conf) / 2

    def q(p):
        pos = p * (len(means) - 1)
        lo, up = int(math.floor(pos)), int(math.ceil(pos))
        if lo == up:
            return means[lo]
        w = pos - lo
        return means[lo] * (1 - w) + means[up] * w
    return stressed.mean(), q(tail), q(1 - tail)


def _pf(v):
    w = v[v > 0].sum()
    l = -v[v < 0].sum()
    if l == 0:
        return 999.0 if w > 0 else 0.0
    return w / l


def _dd(v):
    eq = np.cumsum(v)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(max(0.0, (peak - eq).max())) if len(v) else 0.0


def fold_metric(base, neighbors, idx, spec):
    v = base[idx]
    v = v[~np.isnan(v)]
    if len(v) < spec.minimum_cases:
        return None
    exp, lo, up = _boot_ci(v, spec)
    stab = False
    if len(neighbors) >= 2:
        means = []
        ok = True
        for nb in neighbors:
            w = nb[idx]
            w = w[~np.isnan(w)]
            if len(w) == 0:
                ok = False
                break
            means.append(w.mean())
        stab = ok and min(means) > 0 and max(means) - min(means) <= 0.25
    return dict(n=len(v), exp=exp, lo=lo, up=up, pf=_pf(v), dd=_dd(v),
                cost=lo > 0, stab=stab)


def fails(m, cs):
    out = []
    if m["exp"] <= 0:
        out.append("EXPECTANCY_NOT_POSITIVE")
    if m["lo"] <= 0:
        out.append("CONFIDENCE_INTERVAL_NOT_POSITIVE")
    if m["pf"] < float(cs.minimum_profit_factor):
        out.append("PROFIT_FACTOR_TOO_LOW")
    if m["dd"] > float(cs.maximum_drawdown_r):
        out.append("DRAWDOWN_TOO_HIGH")
    if not m["cost"]:
        out.append("COST_STRESS_FAILED")
    if not m["stab"]:
        out.append("PARAMETERS_UNSTABLE")
    return out


def run_fast(n_sessions, base, neighbors, detail=False):
    """Replica of quant_orchestrator.run decision logic (default specs)."""
    bs = M["bootstrap"].DEFAULT_SPEC
    cs = M["certification"].DEFAULT_SPEC
    folds_idx, hold_idx = plan_indices(n_sessions)
    folds = []
    missing = False
    for idx in folds_idx:
        m = fold_metric(base, neighbors, idx, bs)
        if m is None:
            missing = True
        else:
            folds.append(m)
    reasons = []
    for m in folds:
        reasons += fails(m, cs)
    if reasons:
        return ("REJECT", sorted(set(reasons))) if detail else "REJECT"
    if missing:
        return ("INSUFFICIENT_EVIDENCE", ["FOLD_MISSING"]) if detail else "INSUFFICIENT_EVIDENCE"
    h = fold_metric(base, neighbors, hold_idx, bs)
    if h is None:
        return ("INSUFFICIENT_EVIDENCE", ["HOLDOUT_NOT_EVALUATED"]) if detail else "INSUFFICIENT_EVIDENCE"
    total = sum(m["n"] for m in folds) + h["n"]
    reasons = fails(h, cs)
    if reasons:
        return ("REJECT", sorted(set(reasons))) if detail else "REJECT"
    if total < cs.minimum_effective_trades:
        return ("INSUFFICIENT_EVIDENCE", ["EFFECTIVE_SAMPLE_TOO_SMALL"]) if detail else "INSUFFICIENT_EVIDENCE"
    return ("QUANT_GATE_PASS", ["OK"]) if detail else "QUANT_GATE_PASS"


def dev_folds_pass_fast(n_sessions, base, neighbors):
    """True when every development fold passes (holdout would be opened)."""
    bs = M["bootstrap"].DEFAULT_SPEC
    cs = M["certification"].DEFAULT_SPEC
    folds_idx, unused = plan_indices(n_sessions)
    for idx in folds_idx:
        m = fold_metric(base, neighbors, idx, bs)
        if m is None or fails(m, cs):
            return False
    return True
