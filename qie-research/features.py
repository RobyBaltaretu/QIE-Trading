#!/usr/bin/env python3
"""Deterministic point-in-time technical features for QIE research."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation, localcontext
from typing import NamedTuple


FEATURE_SCHEMA = "qie.feature-vector.v1"
FEATURE_SET = "qie.core-intraday.v1"
OPENING_FEATURE_SET = "qie.opening-intraday.v1"


class FeatureError(ValueError):
    pass


class FeatureValue(NamedTuple):
    name: str
    value: str


class FeatureVector(NamedTuple):
    schema_version: str
    feature_set: str
    symbol: str
    decision_at: datetime.datetime
    market_snapshot_id: str
    market_bars_hash: str
    input_prefix_hash: str
    input_bar_count: int
    values: tuple
    vector_hash: str


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def canonical_hash(value):
    encoded = json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise FeatureError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise FeatureError("%s is not finite" % name)
    return result


def _format(value):
    return format(value.quantize(Decimal("0.00000001")), "f")


def _validate_snapshot(snapshot):
    required = (
        "schema_version", "snapshot_id", "symbol", "decision_at", "bars",
        "bars_hash", "timeframe_seconds",
    )
    if any(not hasattr(snapshot, name) for name in required):
        raise FeatureError("market snapshot contract is incomplete")
    if snapshot.schema_version != "qie.market-data-snapshot.v1":
        raise FeatureError("unsupported market snapshot")
    if canonical_hash(snapshot.bars) != snapshot.bars_hash:
        raise FeatureError("market snapshot hash mismatch")
    if (not isinstance(snapshot.decision_at, datetime.datetime)
            or snapshot.decision_at.tzinfo is None or snapshot.decision_at.utcoffset() is None):
        raise FeatureError("decision timestamp is invalid")
    if snapshot.timeframe_seconds != 300:
        raise FeatureError("core intraday features require five-minute bars")


def compute_core_features(snapshot):
    _validate_snapshot(snapshot)
    bars = tuple(snapshot.bars)
    if len(bars) < 21:
        raise FeatureError("at least 21 point-in-time bars are required")
    for bar in bars:
        if bar.available_at > snapshot.decision_at:
            raise FeatureError("feature input contains future data")
        if str(bar.symbol).strip().upper() != str(snapshot.symbol).strip().upper():
            raise FeatureError("feature input symbol mismatch")
    window = bars[-21:]
    closes = [_decimal(bar.close, "close") for bar in window]
    highs = [_decimal(bar.high, "high") for bar in window]
    lows = [_decimal(bar.low, "low") for bar in window]
    volumes = [_decimal(bar.volume, "volume") for bar in window]
    if any(value <= 0 for value in closes) or any(value < 0 for value in volumes):
        raise FeatureError("feature prices or volumes are invalid")
    with localcontext() as context:
        context.prec = 34
        latest = closes[-1]
        previous = closes[-2]
        return_1_bps = (latest / previous - Decimal(1)) * Decimal(10_000)
        sma20 = sum(closes[-20:]) / Decimal(20)
        distance_sma20_bps = (latest / sma20 - Decimal(1)) * Decimal(10_000)
        returns = [closes[index] / closes[index - 1] - Decimal(1)
                   for index in range(1, len(closes))]
        mean_return = sum(returns) / Decimal(len(returns))
        variance = sum((value - mean_return) ** 2 for value in returns) / Decimal(len(returns))
        realized_vol20_bps = variance.sqrt() * Decimal(10_000)
        true_ranges = []
        for index in range(7, len(window)):
            previous_close = closes[index - 1]
            true_ranges.append(max(
                highs[index] - lows[index],
                abs(highs[index] - previous_close),
                abs(lows[index] - previous_close),
            ))
        atr14 = sum(true_ranges[-14:]) / Decimal(14)
        total_volume = sum(volumes[-20:])
        if total_volume <= 0:
            raise FeatureError("VWAP requires positive volume")
        typical = [(highs[index] + lows[index] + closes[index]) / Decimal(3)
                   for index in range(1, len(window))]
        vwap20 = sum(typical[index] * volumes[index + 1]
                     for index in range(20)) / total_volume
        distance_vwap20_bps = (latest / vwap20 - Decimal(1)) * Decimal(10_000)
        average_prior_volume = sum(volumes[-21:-1]) / Decimal(20)
        relative_volume20 = (volumes[-1] / average_prior_volume
                             if average_prior_volume > 0 else Decimal(0))
    values = (
        FeatureValue("return_1_bps", _format(return_1_bps)),
        FeatureValue("distance_sma20_bps", _format(distance_sma20_bps)),
        FeatureValue("realized_vol20_bps", _format(realized_vol20_bps)),
        FeatureValue("atr14", _format(atr14)),
        FeatureValue("distance_vwap20_bps", _format(distance_vwap20_bps)),
        FeatureValue("relative_volume20", _format(relative_volume20)),
    )
    prefix_hash = canonical_hash(window)
    projection = {
        "schema_version": FEATURE_SCHEMA,
        "feature_set": FEATURE_SET,
        "symbol": str(snapshot.symbol).strip().upper(),
        "decision_at": snapshot.decision_at,
        "market_snapshot_id": snapshot.snapshot_id,
        "market_bars_hash": snapshot.bars_hash,
        "input_prefix_hash": prefix_hash,
        "input_bar_count": len(window),
        "values": values,
    }
    return FeatureVector(
        FEATURE_SCHEMA, FEATURE_SET, projection["symbol"], snapshot.decision_at,
        snapshot.snapshot_id, snapshot.bars_hash, prefix_hash, len(window), values,
        canonical_hash(projection),
    )


def compute_opening_features(snapshot):
    _validate_snapshot(snapshot)
    bars = tuple(snapshot.bars)
    if len(bars) != 4:
        raise FeatureError("opening features require exactly four five-minute bars")
    for bar in bars:
        if (bar.available_at > snapshot.decision_at
                or str(bar.symbol).strip().upper() != str(snapshot.symbol).strip().upper()):
            raise FeatureError("opening feature input is future or mismatched")
    closes = [_decimal(bar.close, "close") for bar in bars]
    highs = [_decimal(bar.high, "high") for bar in bars]
    lows = [_decimal(bar.low, "low") for bar in bars]
    volumes = [_decimal(bar.volume, "volume") for bar in bars]
    if any(value <= 0 for value in closes) or any(value < 0 for value in volumes):
        raise FeatureError("opening prices or volumes are invalid")
    with localcontext() as context:
        context.prec = 34
        returns = [closes[index] / closes[index - 1] - Decimal(1)
                   for index in range(1, len(closes))]
        mean_return = sum(returns) / Decimal(len(returns))
        variance = sum((value - mean_return) ** 2 for value in returns) / Decimal(len(returns))
        sma = sum(closes) / Decimal(len(closes))
        ranges = [highs[index] - lows[index] for index in range(len(bars))]
        total_volume = sum(volumes)
        if total_volume <= 0:
            raise FeatureError("opening VWAP requires positive volume")
        typical = [(highs[index] + lows[index] + closes[index]) / Decimal(3)
                   for index in range(len(bars))]
        vwap = sum(typical[index] * volumes[index] for index in range(len(bars))) / total_volume
        prior_volume = sum(volumes[:-1]) / Decimal(3)
        values = (
            FeatureValue("return_1_bps", _format(returns[-1] * Decimal(10_000))),
            FeatureValue("distance_sma20_bps", _format((closes[-1] / sma - 1) * Decimal(10_000))),
            FeatureValue("realized_vol20_bps", _format(variance.sqrt() * Decimal(10_000))),
            FeatureValue("atr14", _format(sum(ranges) / Decimal(len(ranges)))),
            FeatureValue("distance_vwap20_bps", _format((closes[-1] / vwap - 1) * Decimal(10_000))),
            FeatureValue("relative_volume20", _format(
                volumes[-1] / prior_volume if prior_volume > 0 else Decimal(0),
            )),
        )
    prefix_hash = canonical_hash(bars)
    projection = {
        "schema_version": FEATURE_SCHEMA, "feature_set": OPENING_FEATURE_SET,
        "symbol": str(snapshot.symbol).strip().upper(),
        "decision_at": snapshot.decision_at,
        "market_snapshot_id": snapshot.snapshot_id,
        "market_bars_hash": snapshot.bars_hash,
        "input_prefix_hash": prefix_hash, "input_bar_count": 4,
        "values": values,
    }
    return FeatureVector(
        FEATURE_SCHEMA, OPENING_FEATURE_SET, projection["symbol"],
        snapshot.decision_at, snapshot.snapshot_id, snapshot.bars_hash,
        prefix_hash, 4, values, canonical_hash(projection),
    )


def validate_feature_vector(vector):
    if not isinstance(vector, FeatureVector) or vector.schema_version != FEATURE_SCHEMA:
        raise FeatureError("unsupported feature vector")
    projection = {
        "schema_version": vector.schema_version,
        "feature_set": vector.feature_set,
        "symbol": vector.symbol,
        "decision_at": vector.decision_at,
        "market_snapshot_id": vector.market_snapshot_id,
        "market_bars_hash": vector.market_bars_hash,
        "input_prefix_hash": vector.input_prefix_hash,
        "input_bar_count": vector.input_bar_count,
        "values": vector.values,
    }
    if vector.vector_hash != canonical_hash(projection):
        raise FeatureError("feature vector hash mismatch")
    expected = {FEATURE_SET: 21, OPENING_FEATURE_SET: 4}
    if expected.get(vector.feature_set) != vector.input_bar_count:
        raise FeatureError("feature vector projection is invalid")
    return True
