#!/usr/bin/env python3
"""Frozen dataset -> features -> regime -> strategies -> replay outcomes."""

import datetime
import importlib.util
from pathlib import Path
import hashlib
import json
from decimal import Decimal
from typing import NamedTuple


_window_spec = importlib.util.spec_from_file_location(
    "qie_session_window", Path(__file__).resolve().parents[1] / "qie-research" / "session_window.py")
session_window = importlib.util.module_from_spec(_window_spec)
_window_spec.loader.exec_module(session_window)


class ReplayPipelineError(ValueError):
    pass


class UniverseMetric(NamedTuple):
    symbol: str
    median_dollar_volume_usd: str
    median_spread_bps: str
    source_hash: str
    available_at: datetime.datetime


class CatalystEvidence(NamedTuple):
    symbol: str
    session_date: str
    state: str
    available_at: object
    source_hash: str


class PipelineResult(NamedTuple):
    dataset_id: str
    base_series: tuple
    no_trade_counts: tuple
    skipped_session_groups: int
    run_hash: str
    executions: tuple
    execution_metrics: tuple


def _execution_metrics(rows, strategy_id, variant):
    signals = [r for r in rows if r["status"] in ("COMPLETED", "NO_FILL")]
    fills = [Decimal(r["net_r"]) for r in signals if r["status"] == "COMPLETED"]
    total = sum(fills, Decimal(0))
    return dict(strategy_id=strategy_id, variant=variant, evaluated=len(rows),
                no_trade=len(rows) - len(signals), no_fill=len(signals) - len(fills),
                fills=len(fills), fill_rate=str(Decimal(len(fills)) / len(signals)) if signals else None,
                mean_r_per_signal=str(total / len(signals)) if signals else None,
                mean_r_per_trade=str(total / len(fills)) if fills else None)



def _hash(value):
    def convert(item):
        if isinstance(item, (datetime.date, datetime.datetime)):
            return item.isoformat()
        if hasattr(item, "value") and isinstance(item.value, str):
            return item.value
        if isinstance(item, Decimal):
            return format(item, "f")
        if isinstance(item, tuple) and hasattr(item, "_fields"):
            return {field: convert(getattr(item, field)) for field in item._fields}
        if isinstance(item, (tuple, list)):
            return [convert(child) for child in item]
        if isinstance(item, dict):
            return {str(key): convert(child) for key, child in item.items()}
        return item
    return hashlib.sha256(json.dumps(
        convert(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _values(vector):
    return {item.name: item.value for item in vector.values}


def _snapshot(symbol, bars, decision_at, dataset, point_module):
    source = point_module.SourceRecord(
        dataset.provider, dataset.dataset_id, dataset.feed, dataset.created_at,
        "qie://dataset/" + dataset.dataset_id, dataset.manifest_hash,
        dataset.license_label,
    )
    converted = tuple(point_module.MarketBar(
        bar.symbol, "IEX", bar.feed, bar.timeframe_seconds, bar.event_start,
        bar.event_end, bar.available_at, float(bar.open), float(bar.high),
        float(bar.low), float(bar.close), float(bar.volume), bar.trade_count,
        bar.price_basis, "dataset-raw-v1",
    ) for bar in bars)
    return point_module.build_market_snapshot(
        _hash((dataset.dataset_id, symbol, decision_at, converted)), converted,
        source, decision_at, "universe-" + dataset.manifest_hash[:24],
        required_bars=len(converted), max_age_seconds=10,
    )


def _session_groups(dataset):
    groups = {}
    for bar in dataset.bars:
        groups.setdefault((bar.symbol, bar.event_start.date().isoformat()), []).append(bar)
    return {key: tuple(sorted(rows, key=lambda item: item.event_start))
            for key, rows in groups.items()}


def _benchmark_return(groups, benchmark_symbol, session_date, decision_at, count):
    bars = [bar for bar in groups.get((benchmark_symbol, session_date), ())
            if bar.available_at <= decision_at]
    if len(bars) < count:
        raise ReplayPipelineError("benchmark history is incomplete at decision time")
    window = bars[-count:]
    return format((Decimal(window[-1].close) / Decimal(window[0].close) - 1)
                  * Decimal(10_000), "f")


def _observation(rows, dataset, metric, catalyst, count, benchmark, features_module,
                 point_module, regime_module):
    if len(rows) < count:
        return None
    window = rows[-count:]
    decision_at = window[-1].available_at
    snapshot = _snapshot(window[-1].symbol, window, decision_at, dataset, point_module)
    vector = (features_module.compute_opening_features(snapshot) if count == 4
              else features_module.compute_core_features(snapshot))
    features_module.validate_feature_vector(vector)
    values = _values(vector)
    catalyst_visible = catalyst is not None and catalyst.available_at <= decision_at
    catalyst_state = catalyst.state if catalyst_visible else "UNKNOWN"
    catalyst_at = catalyst.available_at if catalyst_state == "VERIFIED" else None
    symbol_return = format(
        (Decimal(window[-1].close) / Decimal(window[0].close) - 1) * Decimal(10_000), "f",
    )
    result = regime_module.classify_regime(regime_module.RegimeObservation(
        window[-1].symbol, decision_at, vector.vector_hash, symbol_return,
        benchmark(window[-1].event_start.date().isoformat(), decision_at, count),
        values["distance_sma20_bps"], values["realized_vol20_bps"],
        values["relative_volume20"], metric.median_dollar_volume_usd,
        metric.median_spread_bps, catalyst_state, catalyst_at,
    ))
    return snapshot.bars_hash, vector.vector_hash, result, values["relative_volume20"]


def _context(strategy_id, rows, dataset, metric, catalyst, benchmark_symbol,
             groups, session_close, features_module, point_module, regime_module,
             strategies_module, observation=None):
    if observation is None:
        count = 4 if strategy_id == "ORB_LONG_V1" else 21
        observation = _observation(
            rows, dataset, metric, catalyst, count,
            lambda day, at, n: _benchmark_return(groups, benchmark_symbol, day, at, n),
            features_module, point_module, regime_module)
    if observation is None:
        return None
    bars_hash, vector_hash, result, volume = observation
    compatibility = regime_module.strategy_compatibility(result, strategy_id)
    return strategies_module.StrategyContext(
        rows[-1].symbol, rows[-1].available_at, rows[0].event_start,
        session_close, rows, bars_hash, vector_hash, result.result_hash,
        result.primary.value, compatibility.value, result.catalyst.value, volume,
    )


def _strategy_function(strategy_id, strategies_module):
    return {
        "ORB_LONG_V1": strategies_module.orb_long,
        "VWAP_PULLBACK_LONG_V1": strategies_module.vwap_pullback_long,
        "MEAN_REVERSION_LONG_V1": strategies_module.mean_reversion_long,
    }[strategy_id]


def _prepare_candidates(dataset, groups, sessions, specs, metrics, catalysts, benchmark_symbol, modules):
    """Reuse observations only at the same symbol, decision and feature window."""
    from functools import lru_cache

    @lru_cache(maxsize=256)
    def benchmark(day, at, count):
        return _benchmark_return(groups, benchmark_symbol, day, at, count)

    found = {}
    strategies = modules["strategies"]
    for (symbol, day), bars in sorted(groups.items(), key=lambda item: item[0][::-1]):
        metric = metrics.get((symbol, day))
        if symbol == benchmark_symbol or metric is None or metric.available_at > bars[0].event_start:
            continue
        close = sessions[day][1]
        cutoff = session_window.from_close(close).entry_cutoff
        catalyst = catalysts.get((symbol, day))
        # Validate even bars that cannot produce an entry. The full-session
        # snapshot is discarded; only the rolling prefix feeds the strategy.
        _snapshot(symbol, bars, bars[-1].available_at, dataset, modules["point_in_time"])
        if any(a.available_at > b.available_at for a, b in zip(bars, bars[1:])):
            raise ReplayPipelineError("non-monotone availability")
        pending = {key: list(values) for key, values in specs.items()}
        high = max(Decimal(b.high) for b in bars[:3])
        weighted = volume = Decimal(0)
        for index, bar in enumerate(bars):
            if bars[index].available_at >= cutoff or not any(pending.values()):
                break
            current = Decimal(bar.close)
            amount = Decimal(bar.volume)
            typical = (Decimal(bar.high) + Decimal(bar.low) + current) / 3
            weighted += typical * amount
            volume += amount
            if index < 3:
                continue
            rows = bars[:index + 1]
            observations = {}
            vwap = weighted / volume if volume else None
            for strategy_id, remaining in pending.items():
                count = 4 if strategy_id == "ORB_LONG_V1" else 21
                if not remaining or len(rows) < count:
                    continue
                # Necessary conditions only, never sufficient for a trade.
                # Preserve the benchmark availability check even on a miss.
                benchmark(day, bar.available_at, count)
                if count == 4 and not any(Decimal(b.volume) for b in rows[-4:]):
                    raise ReplayPipelineError("zero opening volume")
                if (index > 3 and strategy_id == "ORB_LONG_V1"
                        and all(v.opening_minutes == 15 for v in remaining)):
                    if not (Decimal(rows[-2].close) <= high < current):
                        continue
                if count == 21 and not any(Decimal(b.volume) for b in rows[-20:]):
                    raise ReplayPipelineError("zero rolling volume")
                if strategy_id == "VWAP_PULLBACK_LONG_V1" and vwap is not None:
                    if not Decimal(bar.low) <= vwap < current:
                        continue
                if strategy_id == "MEAN_REVERSION_LONG_V1" and vwap is not None:
                    if not Decimal(bar.open) < current < vwap:
                        continue
                if count not in observations:
                    observations[count] = _observation(
                        rows, dataset, metric, catalyst, count, benchmark, modules["features"],
                        modules["point_in_time"], modules["regime"])
                context = _context(
                    strategy_id, rows, dataset, metric, catalyst, benchmark_symbol, groups,
                    close, modules["features"], modules["point_in_time"], modules["regime"],
                    strategies, observations[count])
                # All variants require compatibility. No incompatible signal
                # is executable, regardless of its target or deviation.
                if context.regime_compatibility != "COMPATIBLE":
                    continue
                for spec in tuple(remaining):
                    signal = _strategy_function(strategy_id, strategies)(context, spec)
                    if signal.status.value == "CANDIDATE" and signal.expires_at <= cutoff:
                        found[strategy_id, spec, symbol, day] = (signal, bars, day)
                        remaining.remove(spec)
    return found


def _one_series(dataset, groups, sessions, strategy_id, spec, metrics, catalysts,
                benchmark_symbol, modules, prepared=None):
    candidates = {}
    records = {}
    config_hash = _hash(spec)
    for (symbol, session_date), session_bars in sorted(groups.items()):
        if symbol == benchmark_symbol:
            continue
        record = dict(strategy_id=strategy_id, config_hash=config_hash, symbol=symbol,
                      session=session_date, status="NO_TRADE", reason="METRIC_UNAVAILABLE")
        records[symbol, session_date] = record
        metric = metrics.get((symbol, session_date))
        screen = metrics.get((None, session_date))
        if screen is not None:
            record["selection_hash"] = screen.snapshot_hash
            if metric is None:
                record.update(reason="UNIVERSE_EXCLUDED",
                              exclusions=dict(screen.exclusions)[symbol])
        if metric is None or metric.available_at > session_bars[0].event_start:
            continue
        if prepared is not None:
            candidate = prepared.get((strategy_id, spec, symbol, session_date))
        else:
            candidate = None
            minimum = 4 if strategy_id == "ORB_LONG_V1" else 21
            indices = (range(3, len(session_bars)) if minimum == 4
                       else range(20, len(session_bars)))
            for index in indices:
                rows = session_bars[:index + 1]
                close = sessions[session_date][1]
                cutoff = session_window.from_close(close).entry_cutoff
                if rows[-1].available_at >= cutoff:
                    break
                context = _context(
                    strategy_id, rows, dataset, metric,
                    catalysts.get((symbol, session_date)), benchmark_symbol, groups,
                    close, modules["features"], modules["point_in_time"], modules["regime"],
                    modules["strategies"],
                )
                signal = _strategy_function(strategy_id, modules["strategies"])(context, spec)
                if signal.status.value == "CANDIDATE" and signal.expires_at <= cutoff:
                    candidate = (signal, session_bars, session_date)
                    break
        if candidate is None:
            record.update(reason="NO_CANDIDATE")
        else:
            record.update(reason="SESSION_PRIORITY", signal_hash=candidate[0].signal_hash)
            existing = candidates.get(session_date)
            if existing is None or (
                    candidate[0].decision_at, candidate[0].symbol
            ) < (existing[0].decision_at, existing[0].symbol):
                candidates[session_date] = candidate
    outcomes = []
    for signal, session_bars, session_date in candidates.values():
        record = records[signal.symbol, session_date]
        bt = modules["backtest"]
        metric = metrics[signal.symbol, session_date]
        screen = metrics.get((None, session_date))
        if screen is not None and not (
                Decimal(str(modules["policy"].DEFAULT_POLICY.universe.min_price_usd))
                <= Decimal(signal.entry_price) <= Decimal(screen.ceiling_usd)):
            record.update(reason="ENTRY_PRICE_OUTSIDE_UNIVERSE")
            continue
        costs = bt.measured_costs(metric.median_spread_bps)
        entry, stop = Decimal(signal.entry_price), Decimal(signal.stop_price)
        if entry <= stop:
            raise ReplayPipelineError("invalid signal risk")
        estimate = bt._cost_breakdown(entry, stop, Decimal(1), costs).total
        record.update(spread_source=metric.source_hash, spread_bps=metric.median_spread_bps,
                      estimated_cost_r=str(estimate / (entry - stop)))
        if estimate > Decimal("0.15") * (entry - stop):
            record.update(reason="COST_LIMIT")
            continue
        replay = modules["backtest"].build_replay_dataset(
            dataset.dataset_id + "-" + signal.symbol + "-" + session_date,
            session_bars, dataset.created_at, dataset.manifest_hash,
            signal.market_snapshot_hash,
        )
        plan = modules["backtest"].TradePlan(
            modules["backtest"].PLAN_SCHEMA, signal.signal_hash, "RESEARCH_ONLY",
            signal.symbol, "LONG", signal.decision_at, signal.expires_at,
            signal.stop_price, signal.target_price, "1", "60",
            signal.market_snapshot_hash, signal.entry_price,
            session_window.from_close(sessions[session_date][1]).flat_by,
        )
        result = modules["backtest"].simulate_trade(
            plan, replay,
            costs,
            modules["backtest"].ExecutionAssumptions(1, 0, "1"),
        )
        record.update(reason=result.reason.value, execution_hash=_hash(result))
        if result.reason.value == "DATA_INCOMPLETE":
            raise ReplayPipelineError("cannot determine exit of filled signal")
        if result.reason.value == "NO_ENTRY":
            record.update(status="NO_FILL", net_r="0")
        if result.outcome.value == "COMPLETED":
            record.update(status="COMPLETED", net_r=str(result.net_r_multiple),
                          cost_quote=str(result.costs.total),
                          cost_r=str(result.costs.total / (entry - stop)),
                          gross_quote=str(result.gross_pnl),
                          initial_risk_quote=str(result.initial_risk))
            outcomes.append(modules["bootstrap"].TradeOutcome(
                session_date, session_bars[-1].available_at, strategy_id, "ALL",
                format(result.net_r_multiple, "f"), _hash((signal, result)),
                format(result.costs.total / result.initial_risk, "f"),
            ))
    return tuple(outcomes), tuple(records.values())


def generate(dataset, universe_metrics, catalyst_evidence, benchmark_symbol, modules,
             sessions, *, reuse=True, daily=None):
    try:
        modules["alpaca_dataset"].validate_dataset(dataset)
    except Exception as exc:
        raise ReplayPipelineError("frozen dataset integrity validation failed") from exc
    if not dataset.certification_eligible:
        raise ReplayPipelineError("pipeline requires a certification-eligible dataset")
    universe_metrics, catalyst_evidence = tuple(universe_metrics), tuple(catalyst_evidence)
    # Static metrics are retained only for isolated audit fixtures.
    if daily is not None and (universe_metrics or not daily):
        raise ReplayPipelineError("ambiguous or missing daily universe")
    metrics = {item.symbol: item for item in universe_metrics}
    catalysts = {(item.symbol, item.session_date): item for item in catalyst_evidence}
    if (len(metrics) != len(universe_metrics) or len(catalysts) != len(catalyst_evidence)
            or (daily is None and not metrics) or not sessions or benchmark_symbol not in dataset.symbols
            or any(not _is_hash(item.source_hash) for item in metrics.values())
            or any(not _is_hash(item.source_hash) for item in catalysts.values())
            or any(not isinstance(item.available_at, datetime.datetime)
                   or item.available_at.utcoffset() is None
                   for item in universe_metrics + catalyst_evidence)):
        raise ReplayPipelineError("pipeline evidence is invalid")
    groups = {}
    source_groups = _session_groups(dataset)
    for (symbol, session_date), rows in source_groups.items():
        if session_date not in sessions:
            continue
        opened, closed = sessions[session_date]
        bars = tuple(bar for bar in rows if opened <= bar.event_start and bar.event_end <= closed)
        if (bars and bars[0].event_start == opened and bars[-1].event_end == closed
                and all(left.event_end == right.event_start for left, right in zip(bars, bars[1:]))):
            groups[(symbol, session_date)] = bars
    groups = {key: rows for key, rows in groups.items() if (benchmark_symbol, key[1]) in groups}
    skipped_session_groups = len(source_groups) - len(groups)
    if not any(symbol != benchmark_symbol for symbol, unused_date in groups):
        raise ReplayPipelineError("no complete regular sessions for the benchmark and candidates")
    if daily is None:
        metrics = {key: metrics[key[0]] for key in groups if key[0] in metrics}
    else:
        metrics = {}
        if set(daily) != {day for _, day in source_groups}:
            raise ReplayPipelineError("daily universe coverage mismatch")
        for day, screen in daily.items():
            if screen.created_at != sessions[day][0] or not _is_hash(screen.fx_source_hash):
                raise ReplayPipelineError("daily universe provenance mismatch")
            expected = set(dataset.symbols) - {benchmark_symbol}
            if ({s for s, d in groups if d == day} != set(dataset.symbols)
                    or set(screen.symbols) | set(dict(screen.exclusions)) != expected):
                raise ReplayPipelineError("incomplete daily candidate or benchmark data")
            metrics[None, day] = screen
            for asset, row in screen.included:
                metrics[asset.symbol, day] = UniverseMetric(
                    asset.symbol, row.median_dollar_volume_usd, row.median_spread_bps,
                    row.dataset_hash, screen.created_at)
    base_specs = {
        "ORB_LONG_V1": modules["strategies"].OrbSpec(),
        "VWAP_PULLBACK_LONG_V1": modules["strategies"].VwapPullbackSpec(),
        "MEAN_REVERSION_LONG_V1": modules["strategies"].MeanReversionSpec(),
    }
    neighbor_specs = {
        "ORB_LONG_V1": (modules["strategies"].OrbSpec(target_r="1.4"),
                        modules["strategies"].OrbSpec(target_r="1.6")),
        "VWAP_PULLBACK_LONG_V1": (
            modules["strategies"].VwapPullbackSpec(target_r="1.4"),
            modules["strategies"].VwapPullbackSpec(target_r="1.6")),
        "MEAN_REVERSION_LONG_V1": (
            modules["strategies"].MeanReversionSpec(minimum_deviation_bps="18"),
            modules["strategies"].MeanReversionSpec(minimum_deviation_bps="22")),
    }
    prepared = None
    if reuse:
        specs = {key: (base,) + neighbor_specs[key] for key, base in base_specs.items()}
        prepared = _prepare_candidates(dataset, groups, sessions, specs, metrics, catalysts,
                                       benchmark_symbol, modules)
    series = []
    counts = []
    executions = []
    summaries = []
    for strategy_id, base_spec in base_specs.items():
        outcomes, rows = _one_series(
            dataset, groups, sessions, strategy_id, base_spec, metrics, catalysts,
            benchmark_symbol, modules, prepared,
        )
        executions.extend(rows)
        summary = _execution_metrics(rows, strategy_id, "base")
        summaries.append(summary)
        variants = []
        for index, variant_spec in enumerate(neighbor_specs[strategy_id], 1):
            variant_outcomes, rows = _one_series(
                dataset, groups, sessions, strategy_id, variant_spec, metrics, catalysts,
                benchmark_symbol, modules, prepared,
            )
            executions.extend(rows)
            summaries.append(_execution_metrics(rows, strategy_id, "neighbor-%d" % index))
            variants.append(modules["quant_metrics"].VariantSeries(
                "neighbor-%d" % index, _hash(variant_spec), variant_outcomes,
            ))
        series.append(modules["quant_metrics"].EvaluationSeries(
            strategy_id, "ALL", outcomes, tuple(variants),
        ))
        counts.append((strategy_id, summary["no_trade"]))
    projection = (dataset.manifest_hash, sorted(universe_metrics), sorted(catalyst_evidence),
                  sessions, tuple(series), tuple(counts), skipped_session_groups, executions, summaries)
    return PipelineResult(dataset.dataset_id, tuple(series), tuple(counts),
                          skipped_session_groups, _hash(projection), tuple(executions), tuple(summaries))
