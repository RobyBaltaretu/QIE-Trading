#!/usr/bin/env python3
"""E07 - Benchmarks de rendimiento con datos sinteticos (sin red, sin secretos).

Mide, importando el codigo del repo sin modificarlo:
  P1  alpaca_dataset.build_dataset + validate_dataset para 25 simbolos x N dias (5Min,
      78 barras/sesion: es el timeframe real del pipeline, alpaca_adapter.py:91).
  P2  replay_pipeline.generate (features -> regimen -> 3 estrategias x 3 variantes -> backtest).
  P3  coste unitario de features.compute_core_features / regime.classify_regime.
  P4  latencia interna de la ruta paper: reservations.reserve, risk_ledger.state,
      runtime.dashboard_state con ledgers vacios, readiness_registry.latest con K eventos.
Memoria: pico RSS del proceso (resource.ru_maxrss) tras cada fase.

Uso: python3 -I E07_perf.py <raiz_repo> [dias separados por coma, p.ej. 1,5,20]
"""

import datetime
import importlib.util
import json
import os
import random
try:
    import resource
except ImportError:
    resource = None
import shutil
import sys
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
DAYS = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "1,5").split(",")]
WORK = "/tmp/qie-audit-E07/perf"
UTC = datetime.timezone.utc
SYMBOLS = ["SPY"] + ["S%02d" % i for i in range(1, 25)]   # 25 instrumentos


def load(folder, name):
    spec = importlib.util.spec_from_file_location(
        "e07p_" + name, os.path.join(ROOT, folder, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


R = {n: load("qie-research", n) for n in (
    "alpaca_adapter", "alpaca_dataset", "features", "point_in_time", "regime",
    "strategies", "backtest", "bootstrap", "quant_metrics", "replay_pipeline")}
P = {n: load("qie-paper", n) for n in (
    "reservations", "risk_ledger", "runtime", "oms", "observability", "performance",
    "readiness_registry")}


def rss_mb():
    if resource is None:
        return None
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)


def sessions_for(days):
    result, day = {}, datetime.date(2026, 1, 5)
    while len(result) < days:
        if day.weekday() < 5:
            start = datetime.datetime(day.year, day.month, day.day, 14, 30, tzinfo=UTC)
            result[day.isoformat()] = (start, start + datetime.timedelta(hours=6, minutes=30))
        day += datetime.timedelta(days=1)
    return result


def synthetic_pages(sessions, seed=7):
    rng = random.Random(seed)
    adapter = R["alpaca_adapter"]
    rows = []
    for symbol in SYMBOLS:
        price = 100.0 if symbol == "SPY" else rng.uniform(20, 300)
        for _date, (start, end) in sorted(sessions.items()):
            for index in range(int((end - start).total_seconds() // 300)):
                opened = start + datetime.timedelta(minutes=5 * index)
                change = rng.gauss(0.0002, 0.003)
                open_p = price
                close_p = max(1.0, price * (1 + change))
                high = max(open_p, close_p) * (1 + abs(rng.gauss(0, 0.001)))
                low = min(open_p, close_p) * (1 - abs(rng.gauss(0, 0.001)))
                volume = rng.randint(20_000, 200_000)
                rows.append(adapter.RawAlpacaBar(
                    symbol, opened, "%.4f" % open_p, "%.4f" % high, "%.4f" % low,
                    "%.4f" % close_p, str(volume), rng.randint(50, 500),
                    "%.4f" % ((high + low + close_p) / 3)))
                price = close_p
    # Paginas de hasta 10.000 barras, ordenadas por (simbolo, tiempo) como Alpaca.
    pages = []
    for offset in range(0, len(rows), 10_000):
        chunk = tuple(rows[offset:offset + 10_000])
        pages.append(adapter.ParsedBarsPage(
            adapter.ADAPTER_VERSION, "%064x" % (offset + 1),
            datetime.datetime(2026, 11, 30, 22, tzinfo=UTC), "%064x" % (offset + 2),
            chunk, None))
    return tuple(pages), len(rows)


def bench_research(days):
    out = {"days": days, "symbols": len(SYMBOLS)}
    sessions = sessions_for(days)
    t0 = time.perf_counter()
    pages, bars = synthetic_pages(sessions)
    out["bars"] = bars
    out["synthetic_generation_s"] = round(time.perf_counter() - t0, 3)
    model = R["alpaca_dataset"].AvailabilityModel(
        "qie.bar-end-delay.v1", 5, "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "c" * 64)
    t0 = time.perf_counter()
    dataset = R["alpaca_dataset"].build_dataset(pages, model, (), datetime.datetime(2026, 12, 1, tzinfo=UTC))
    out["build_dataset_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    R["alpaca_dataset"].validate_dataset(dataset)
    out["validate_dataset_s"] = round(time.perf_counter() - t0, 3)
    first_open = min(v[0] for v in sessions.values())
    metrics = tuple(R["replay_pipeline"].UniverseMetric(
        s, "50000000", "3", "d" * 64, first_open - datetime.timedelta(days=1)) for s in SYMBOLS)
    catalysts = tuple(R["replay_pipeline"].CatalystEvidence(
        s, d, "NONE", first_open - datetime.timedelta(days=1), "e" * 64)
        for s in SYMBOLS for d in sessions)
    modules = {k: R[k] for k in ("alpaca_dataset", "features", "point_in_time", "regime",
                                 "strategies", "backtest", "bootstrap", "quant_metrics")}
    t0 = time.perf_counter()
    result = R["replay_pipeline"].generate(
        dataset, metrics, catalysts, "SPY", modules, sessions, reuse="--reference" not in sys.argv)
    elapsed = time.perf_counter() - t0
    out["replay_generate_s"] = round(elapsed, 3)
    out["run_hash"] = result.run_hash
    out["replay_ms_per_symbol_session"] = round(1000 * elapsed / ((len(SYMBOLS) - 1) * days), 2)
    out["outcomes_per_strategy"] = {s.strategy_id: len(s.outcomes) for s in result.base_series}
    out["no_trade_counts"] = dict(result.no_trade_counts)
    out["peak_rss_mb"] = rss_mb()
    return out, dataset, sessions


def bench_units(dataset):
    out = {}
    bars = [b for b in dataset.bars if b.symbol == "S01"][:21]
    point = R["point_in_time"]
    source = point.SourceRecord(dataset.provider, dataset.dataset_id, dataset.feed,
                                dataset.created_at, "qie://dataset/x", dataset.manifest_hash,
                                dataset.license_label)
    converted = tuple(point.MarketBar(b.symbol, "IEX", b.feed, b.timeframe_seconds, b.event_start,
                                      b.event_end, b.available_at, float(b.open), float(b.high),
                                      float(b.low), float(b.close), float(b.volume), b.trade_count,
                                      b.price_basis, "dataset-raw-v1") for b in bars)
    n = 300
    t0 = time.perf_counter()
    for _ in range(n):
        snap = point.build_market_snapshot("f" * 64, converted, source, bars[-1].available_at,
                                           "u" * 24, required_bars=21, max_age_seconds=10)
    out["build_market_snapshot_us"] = round(1e6 * (time.perf_counter() - t0) / n, 1)
    t0 = time.perf_counter()
    for _ in range(n):
        vector = R["features"].compute_core_features(snap)
    out["compute_core_features_us"] = round(1e6 * (time.perf_counter() - t0) / n, 1)
    return out


def bench_paper():
    out = {}
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK)
    now = datetime.datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
    res = P["reservations"].connect(os.path.join(WORK, "reservations.sqlite3"))
    n = 200
    t0 = time.perf_counter()
    for i in range(n):
        risk_hash = "%064x" % (i + 1)
        rid = P["reservations"].derive_reservation_id("rec-%d" % i, risk_hash)
        # expiran al instante para no agotar el limite agregado
        P["reservations"].reserve(res, rid, "%064x" % (10**6 + i), risk_hash, 1, 1,
                                  now + datetime.timedelta(seconds=i),
                                  now + datetime.timedelta(seconds=i, microseconds=1))
    out["reservations_reserve_ms"] = round(1000 * (time.perf_counter() - t0) / n, 3)
    res.close()
    runtime = P["runtime"].open_runtime(os.path.join(WORK, "rt"), P["oms"], P["reservations"],
                                        P["risk_ledger"], P["observability"], P["performance"])
    flags = {k: False for k in P["runtime"].EXTERNAL_FLAGS}
    t0 = time.perf_counter()
    for _ in range(100):
        P["runtime"].dashboard_state(runtime, flags, now, P["oms"], P["risk_ledger"],
                                     P["observability"], P["performance"])
    out["dashboard_state_empty_ms"] = round(1000 * (time.perf_counter() - t0) / 100, 3)
    P["runtime"].close_runtime(runtime)
    artifact = os.path.join(WORK, "artifact.json")
    with open(artifact, "w") as fh:
        fh.write("{}")
    import hashlib
    digest = hashlib.sha256(b"{}").hexdigest()
    reg = P["readiness_registry"].connect(os.path.join(WORK, "readiness.sqlite3"))
    timings = {}
    count = 0
    for target in (10, 100, 1000):
        while count < target:
            P["readiness_registry"].record(reg, "FX", "VERIFIED", digest, artifact,
                                           now + datetime.timedelta(seconds=count))
            count += 1
        t0 = time.perf_counter()
        for _ in range(20):
            P["readiness_registry"].latest(reg, now + datetime.timedelta(days=1))
        timings[str(target)] = round(1000 * (time.perf_counter() - t0) / 20, 2)
    reg.close()
    out["readiness_latest_ms_by_events"] = timings
    out["peak_rss_mb"] = rss_mb()
    return out


if __name__ == "__main__":
    report = {"python": sys.version.split()[0], "research": [], "units": None, "paper": None}
    dataset = None
    for days in DAYS:
        item, dataset, _sessions = bench_research(days)
        print(json.dumps(item))
        report["research"].append(item)
    if "--research-only" in sys.argv:
        sys.exit(0)
    report["units"] = bench_units(dataset)
    print(json.dumps(report["units"]))
    report["paper"] = bench_paper()
    print(json.dumps(report["paper"]))
    with open("/tmp/qie-audit-E07/perf.json", "w") as fh:
        json.dump(report, fh, indent=1)
