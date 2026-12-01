#!/usr/bin/env python3
"""Deterministic, explainable market-regime baseline for QIE research."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


REGIME_SCHEMA = "qie.regime-result.v1"
REGIME_SPEC_VERSION = "qie.regime-baseline.v1"


class RegimeError(ValueError):
    pass


class PrimaryRegime(str, Enum):
    UPWARD_TREND = "UPWARD_TREND"
    DOWNWARD_TREND = "DOWNWARD_TREND"
    SIDEWAYS = "SIDEWAYS"
    COMPRESSION = "COMPRESSION"
    EXTREME_VOLATILITY = "EXTREME_VOLATILITY"
    INSUFFICIENT_LIQUIDITY = "INSUFFICIENT_LIQUIDITY"
    UNCERTAIN = "UNCERTAIN"


class CatalystState(str, Enum):
    NONE = "NONE"
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"


class StrategyCompatibility(str, Enum):
    COMPATIBLE = "COMPATIBLE"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNKNOWN = "UNKNOWN"


class RegimeSpec(NamedTuple):
    version: str
    trend_distance_bps: str
    trend_return_bps: str
    sideways_distance_bps: str
    sideways_return_bps: str
    compression_vol_bps: str
    extreme_vol_bps: str
    minimum_relative_volume: str
    minimum_median_dollar_volume_usd: str
    maximum_spread_bps: str


class RegimeObservation(NamedTuple):
    symbol: str
    decision_at: datetime.datetime
    feature_vector_hash: str
    symbol_return_20_bps: str
    benchmark_return_20_bps: str
    distance_sma20_bps: str
    realized_vol20_bps: str
    relative_volume20: str
    median_dollar_volume_usd: str
    spread_bps: str
    catalyst_state: str
    catalyst_available_at: object


class RegimeResult(NamedTuple):
    schema_version: str
    spec_version: str
    symbol: str
    decision_at: datetime.datetime
    feature_vector_hash: str
    primary: PrimaryRegime
    catalyst: CatalystState
    reasons: tuple
    result_hash: str


DEFAULT_SPEC = RegimeSpec(
    version=REGIME_SPEC_VERSION,
    trend_distance_bps="20",
    trend_return_bps="30",
    sideways_distance_bps="20",
    sideways_return_bps="30",
    compression_vol_bps="8",
    extreme_vol_bps="75",
    minimum_relative_volume="0.25",
    minimum_median_dollar_volume_usd="20000000",
    maximum_spread_bps="20",
)


def _decimal(value, name):
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError) as exc:
        raise RegimeError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise RegimeError("%s is not finite" % name)
    return result


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _canonical_hash(value):
    def convert(item):
        if isinstance(item, datetime.datetime):
            return item.isoformat()
        if isinstance(item, Enum):
            return item.value
        if isinstance(item, tuple) and hasattr(item, "_fields"):
            return {key: convert(getattr(item, key)) for key in item._fields}
        if isinstance(item, (tuple, list)):
            return [convert(part) for part in item]
        if isinstance(item, dict):
            return {str(key): convert(part) for key, part in item.items()}
        return item
    encoded = json.dumps(
        convert(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_spec(spec):
    if not isinstance(spec, RegimeSpec) or spec.version != REGIME_SPEC_VERSION:
        raise RegimeError("unsupported regime specification")
    values = [_decimal(getattr(spec, name), name) for name in spec._fields[1:]]
    if any(value <= 0 for value in values):
        raise RegimeError("regime thresholds must be positive")
    if _decimal(spec.compression_vol_bps, "compression") >= _decimal(spec.extreme_vol_bps, "extreme"):
        raise RegimeError("volatility thresholds are inconsistent")


def classify_regime(observation, spec=DEFAULT_SPEC):
    _validate_spec(spec)
    if not isinstance(observation, RegimeObservation):
        raise RegimeError("regime observation is invalid")
    decision_at = _utc(observation.decision_at)
    if decision_at is None or not str(observation.symbol).strip() or not _is_hash(observation.feature_vector_hash):
        raise RegimeError("regime observation provenance is invalid")
    try:
        catalyst = CatalystState(observation.catalyst_state)
    except ValueError as exc:
        raise RegimeError("catalyst state is invalid") from exc
    catalyst_at = observation.catalyst_available_at
    if catalyst == CatalystState.VERIFIED:
        catalyst_at = _utc(catalyst_at)
        if catalyst_at is None or catalyst_at > decision_at:
            raise RegimeError("verified catalyst is not point-in-time")
    elif catalyst_at is not None:
        raise RegimeError("non-verified catalyst must not carry a timestamp")
    symbol_return = _decimal(observation.symbol_return_20_bps, "symbol return")
    benchmark_return = _decimal(observation.benchmark_return_20_bps, "benchmark return")
    distance = _decimal(observation.distance_sma20_bps, "SMA distance")
    volatility = _decimal(observation.realized_vol20_bps, "realized volatility")
    relative_volume = _decimal(observation.relative_volume20, "relative volume")
    dollar_volume = _decimal(observation.median_dollar_volume_usd, "dollar volume")
    spread = _decimal(observation.spread_bps, "spread")
    if volatility < 0 or relative_volume < 0 or dollar_volume < 0 or spread < 0:
        raise RegimeError("regime observation contains negative measurements")
    reasons = []
    if (relative_volume < _decimal(spec.minimum_relative_volume, "minimum relative volume")
            or dollar_volume < _decimal(spec.minimum_median_dollar_volume_usd, "minimum dollar volume")
            or spread > _decimal(spec.maximum_spread_bps, "maximum spread")):
        primary = PrimaryRegime.INSUFFICIENT_LIQUIDITY
        reasons.append("LIQUIDITY_GATE_FAILED")
    elif volatility >= _decimal(spec.extreme_vol_bps, "extreme volatility"):
        primary = PrimaryRegime.EXTREME_VOLATILITY
        reasons.append("EXTREME_VOLATILITY_GATE")
    elif (volatility <= _decimal(spec.compression_vol_bps, "compression volatility")
          and abs(distance) < _decimal(spec.sideways_distance_bps, "sideways distance")):
        primary = PrimaryRegime.COMPRESSION
        reasons.append("LOW_VOLATILITY_COMPRESSION")
    elif (distance >= _decimal(spec.trend_distance_bps, "trend distance")
          and symbol_return >= _decimal(spec.trend_return_bps, "trend return")
          and benchmark_return > -_decimal(spec.sideways_return_bps, "benchmark floor")):
        primary = PrimaryRegime.UPWARD_TREND
        reasons.append("POSITIVE_TREND_CONSENSUS")
    elif (distance <= -_decimal(spec.trend_distance_bps, "trend distance")
          and symbol_return <= -_decimal(spec.trend_return_bps, "trend return")):
        primary = PrimaryRegime.DOWNWARD_TREND
        reasons.append("NEGATIVE_TREND_CONSENSUS")
    elif (abs(distance) < _decimal(spec.sideways_distance_bps, "sideways distance")
          and abs(symbol_return) < _decimal(spec.sideways_return_bps, "sideways return")):
        primary = PrimaryRegime.SIDEWAYS
        reasons.append("LOW_DIRECTIONAL_DISPLACEMENT")
    else:
        primary = PrimaryRegime.UNCERTAIN
        reasons.append("OBSERVABLES_DISAGREE")
    if catalyst == CatalystState.VERIFIED:
        reasons.append("VERIFIED_CATALYST")
    elif catalyst == CatalystState.UNKNOWN:
        reasons.append("CATALYST_UNKNOWN")
    projection = {
        "schema_version": REGIME_SCHEMA,
        "spec_version": spec.version,
        "symbol": str(observation.symbol).strip().upper(),
        "decision_at": decision_at,
        "feature_vector_hash": observation.feature_vector_hash,
        "primary": primary,
        "catalyst": catalyst,
        "reasons": tuple(reasons),
    }
    return RegimeResult(
        REGIME_SCHEMA, spec.version, projection["symbol"], decision_at,
        observation.feature_vector_hash, primary, catalyst, tuple(reasons),
        _canonical_hash(projection),
    )


def validate_regime_result(result):
    if not isinstance(result, RegimeResult) or result.schema_version != REGIME_SCHEMA:
        raise RegimeError("unsupported regime result")
    projection = {
        "schema_version": result.schema_version,
        "spec_version": result.spec_version,
        "symbol": result.symbol,
        "decision_at": result.decision_at,
        "feature_vector_hash": result.feature_vector_hash,
        "primary": result.primary,
        "catalyst": result.catalyst,
        "reasons": result.reasons,
    }
    if (result.spec_version != REGIME_SPEC_VERSION
            or _utc(result.decision_at) is None
            or not _is_hash(result.feature_vector_hash)
            or result.result_hash != _canonical_hash(projection)):
        raise RegimeError("regime result integrity check failed")
    return True


def strategy_compatibility(result, strategy_id):
    validate_regime_result(result)
    if result.primary in {
            PrimaryRegime.UNCERTAIN, PrimaryRegime.INSUFFICIENT_LIQUIDITY,
            PrimaryRegime.EXTREME_VOLATILITY} or result.catalyst == CatalystState.UNKNOWN:
        return StrategyCompatibility.UNKNOWN
    allowed = {
        "ORB_LONG_V1": {PrimaryRegime.UPWARD_TREND, PrimaryRegime.COMPRESSION},
        "VWAP_PULLBACK_LONG_V1": {PrimaryRegime.UPWARD_TREND},
        "MEAN_REVERSION_LONG_V1": {PrimaryRegime.SIDEWAYS},
    }
    if strategy_id not in allowed:
        raise RegimeError("unknown strategy compatibility rule")
    return (StrategyCompatibility.COMPATIBLE
            if result.primary in allowed[strategy_id]
            else StrategyCompatibility.INCOMPATIBLE)
