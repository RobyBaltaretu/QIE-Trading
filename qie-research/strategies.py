#!/usr/bin/env python3
"""Versioned long-only MVP strategy baselines for QIE research."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


SIGNAL_SCHEMA = "qie.strategy-signal.v1"


class StrategyError(ValueError):
    pass


class SignalStatus(str, Enum):
    CANDIDATE = "CANDIDATE"
    NO_TRADE = "NO_TRADE"


class StrategyContext(NamedTuple):
    symbol: str
    decision_at: datetime.datetime
    session_open: datetime.datetime
    session_close: datetime.datetime
    bars: tuple
    market_snapshot_hash: str
    feature_vector_hash: str
    regime_result_hash: str
    regime_primary: str
    regime_compatibility: str
    catalyst_state: str
    relative_volume20: str


class StrategySignal(NamedTuple):
    schema_version: str
    strategy_id: str
    strategy_version: str
    symbol: str
    side: str
    decision_at: datetime.datetime
    expires_at: datetime.datetime
    status: SignalStatus
    entry_price: object
    stop_price: object
    target_price: object
    market_snapshot_hash: str
    feature_vector_hash: str
    regime_result_hash: str
    reasons: tuple
    signal_hash: str


class OrbSpec(NamedTuple):
    version: str = "1.0.0"
    opening_minutes: int = 15
    minimum_relative_volume: str = "1.0"
    target_r: str = "1.5"
    expiry_minutes: int = 15


class VwapPullbackSpec(NamedTuple):
    version: str = "1.0.0"
    minimum_relative_volume: str = "0.75"
    target_r: str = "1.5"
    expiry_minutes: int = 10


class MeanReversionSpec(NamedTuple):
    version: str = "1.0.0"
    minimum_deviation_bps: str = "20"
    atr_stop_fraction: str = "0.25"
    expiry_minutes: int = 15


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise StrategyError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise StrategyError("%s is not finite" % name)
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


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _hash(value):
    return hashlib.sha256(json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _validate_context(context, minimum_bars):
    if not isinstance(context, StrategyContext):
        raise StrategyError("strategy context is invalid")
    decision, opened, closed = map(
        _utc, (context.decision_at, context.session_open, context.session_close),
    )
    if (None in (decision, opened, closed) or opened >= closed or decision > closed
            or not str(context.symbol).strip() or len(context.bars) < minimum_bars
            or not all(_is_hash(value) for value in (
                context.market_snapshot_hash, context.feature_vector_hash,
                context.regime_result_hash))):
        raise StrategyError("strategy context provenance is invalid")
    if context.regime_compatibility not in {"COMPATIBLE", "INCOMPATIBLE", "UNKNOWN"}:
        raise StrategyError("regime compatibility is invalid")
    if context.regime_primary not in {
            "UPWARD_TREND", "DOWNWARD_TREND", "SIDEWAYS", "COMPRESSION",
            "EXTREME_VOLATILITY", "INSUFFICIENT_LIQUIDITY", "UNCERTAIN"}:
        raise StrategyError("regime primary label is invalid")
    if context.catalyst_state not in {"NONE", "VERIFIED", "UNKNOWN"}:
        raise StrategyError("catalyst state is invalid")
    if _decimal(context.relative_volume20, "relative volume") < 0:
        raise StrategyError("relative volume is negative")
    previous_end = None
    for bar in context.bars:
        start, end, available = map(
            _utc, (bar.event_start, bar.event_end, bar.available_at),
        )
        prices = tuple(_decimal(value, "bar price") for value in (
            bar.open, bar.high, bar.low, bar.close,
        ))
        if (str(bar.symbol).strip().upper() != str(context.symbol).strip().upper()
                or getattr(bar, "timeframe_seconds", None) != 300
                or None in (start, end, available) or (end - start).total_seconds() != 300
                or available > decision or start < opened or end > closed
                or (previous_end is not None and start != previous_end)
                or min(prices) <= 0 or prices[1] < max(prices) or prices[2] > min(prices)):
            raise StrategyError("bars are incomplete, reordered or invalid")
        previous_end = end
    return decision, opened, closed


def _signal(strategy_id, version, context, status, reasons, entry=None, stop=None,
            target=None, expiry_minutes=10):
    decision, unused_open, closed = _validate_context(context, 1)
    expires = min(decision + datetime.timedelta(minutes=expiry_minutes), closed)
    if status == SignalStatus.CANDIDATE:
        entry, stop, target = map(_decimal, (entry, stop, target),
                                  ("entry", "stop", "target"))
        if not stop < entry < target:
            raise StrategyError("long-only signal price geometry is invalid")
        values = tuple(format(value.quantize(Decimal("0.0001")), "f")
                       for value in (entry, stop, target))
        entry, stop, target = values
    elif any(value is not None for value in (entry, stop, target)):
        raise StrategyError("NO_TRADE must not contain executable prices")
    projection = {
        "schema_version": SIGNAL_SCHEMA,
        "strategy_id": strategy_id,
        "strategy_version": version,
        "symbol": str(context.symbol).strip().upper(),
        "side": "LONG",
        "decision_at": decision,
        "expires_at": expires,
        "status": status,
        "entry_price": entry,
        "stop_price": stop,
        "target_price": target,
        "market_snapshot_hash": context.market_snapshot_hash,
        "feature_vector_hash": context.feature_vector_hash,
        "regime_result_hash": context.regime_result_hash,
        "reasons": tuple(reasons),
    }
    return StrategySignal(
        SIGNAL_SCHEMA, strategy_id, version, projection["symbol"], "LONG",
        decision, expires, status, entry, stop, target,
        context.market_snapshot_hash, context.feature_vector_hash,
        context.regime_result_hash, tuple(reasons), _hash(projection),
    )


def _gated(context, strategy_id, version, expiry):
    if context.regime_compatibility != "COMPATIBLE":
        return _signal(
            strategy_id, version, context, SignalStatus.NO_TRADE,
            ("REGIME_%s" % context.regime_compatibility,), expiry_minutes=expiry,
        )
    if context.catalyst_state == "UNKNOWN":
        return _signal(
            strategy_id, version, context, SignalStatus.NO_TRADE,
            ("CATALYST_UNKNOWN",), expiry_minutes=expiry,
        )
    return None


def orb_long(context, spec=OrbSpec()):
    unused_decision, opened, unused_closed = _validate_context(context, 4)
    if (not isinstance(spec, OrbSpec) or spec.opening_minutes != 15
            or spec.expiry_minutes <= 0 or _decimal(spec.target_r, "target R") <= 0
            or _decimal(spec.minimum_relative_volume, "relative volume") <= 0):
        raise StrategyError("ORB specification is invalid")
    opening_count = spec.opening_minutes // 5
    opening = context.bars[:opening_count]
    for index, bar in enumerate(opening):
        expected = opened + datetime.timedelta(minutes=5 * index)
        if _utc(bar.event_start) != expected:
            raise StrategyError("ORB opening range is incomplete")
    gated = _gated(context, "ORB_LONG_V1", spec.version, spec.expiry_minutes)
    if gated:
        return gated
    if _decimal(context.relative_volume20, "relative volume") < _decimal(
            spec.minimum_relative_volume, "minimum relative volume"):
        return _signal(
            "ORB_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("RELATIVE_VOLUME_TOO_LOW",), expiry_minutes=spec.expiry_minutes,
        )
    range_high = max(_decimal(bar.high, "opening high") for bar in opening)
    range_low = min(_decimal(bar.low, "opening low") for bar in opening)
    breakout = context.bars[-1]
    entry = _decimal(breakout.close, "breakout close")
    if _utc(breakout.event_start) < opened + datetime.timedelta(minutes=15) or entry <= range_high:
        return _signal(
            "ORB_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("NO_CONFIRMED_BREAKOUT",), expiry_minutes=spec.expiry_minutes,
        )
    if _decimal(context.bars[-2].close, "previous close") > range_high:
        return _signal(
            "ORB_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("BREAKOUT_ALREADY_OCCURRED",), expiry_minutes=spec.expiry_minutes,
        )
    stop = (range_high + range_low) / Decimal(2)
    risk = entry - stop
    if risk <= 0:
        return _signal(
            "ORB_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("INVALID_OPENING_RANGE_RISK",), expiry_minutes=spec.expiry_minutes,
        )
    target = entry + risk * _decimal(spec.target_r, "target R")
    return _signal(
        "ORB_LONG_V1", spec.version, context, SignalStatus.CANDIDATE,
        ("OPENING_RANGE_COMPLETE", "CLOSE_ABOVE_RANGE", "REGIME_COMPATIBLE"),
        entry, stop, target, spec.expiry_minutes,
    )


def _vwap_and_atr(bars):
    volumes = [_decimal(bar.volume, "volume") for bar in bars]
    if any(value < 0 for value in volumes) or sum(volumes) <= 0:
        raise StrategyError("VWAP requires positive aggregate volume")
    typical = [sum((_decimal(bar.high, "high"), _decimal(bar.low, "low"),
                    _decimal(bar.close, "close"))) / Decimal(3) for bar in bars]
    vwap = sum(price * volume for price, volume in zip(typical, volumes)) / sum(volumes)
    ranges = []
    for index in range(1, len(bars)):
        high, low = _decimal(bars[index].high, "high"), _decimal(bars[index].low, "low")
        previous = _decimal(bars[index - 1].close, "previous close")
        ranges.append(max(high - low, abs(high - previous), abs(low - previous)))
    atr = sum(ranges[-14:]) / Decimal(min(14, len(ranges)))
    return vwap, atr


def vwap_pullback_long(context, spec=VwapPullbackSpec()):
    unused_decision, opened, unused_close = _validate_context(context, 21)
    if _utc(context.bars[0].event_start) != opened:
        raise StrategyError("VWAP session input does not start at the open")
    if (not isinstance(spec, VwapPullbackSpec) or spec.expiry_minutes <= 0
            or _decimal(spec.minimum_relative_volume, "relative volume") <= 0
            or _decimal(spec.target_r, "target R") <= 0):
        raise StrategyError("VWAP Pullback specification is invalid")
    gated = _gated(context, "VWAP_PULLBACK_LONG_V1", spec.version, spec.expiry_minutes)
    if gated:
        return gated
    if context.regime_primary != "UPWARD_TREND" or _decimal(
            context.relative_volume20, "relative volume") < _decimal(
                spec.minimum_relative_volume, "minimum relative volume"):
        return _signal(
            "VWAP_PULLBACK_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("TREND_OR_VOLUME_GATE_FAILED",), expiry_minutes=spec.expiry_minutes,
        )
    vwap, atr = _vwap_and_atr(context.bars)
    latest = context.bars[-1]
    low, close = _decimal(latest.low, "low"), _decimal(latest.close, "close")
    if not low <= vwap < close:
        return _signal(
            "VWAP_PULLBACK_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("NO_VWAP_TOUCH_AND_RECLAIM",), expiry_minutes=spec.expiry_minutes,
        )
    stop = min(low, vwap - atr / Decimal(2))
    risk = close - stop
    return _signal(
        "VWAP_PULLBACK_LONG_V1", spec.version, context, SignalStatus.CANDIDATE,
        ("UPWARD_TREND", "VWAP_RECLAIM", "REGIME_COMPATIBLE"),
        close, stop, close + risk * _decimal(spec.target_r, "target R"),
        spec.expiry_minutes,
    )


def mean_reversion_long(context, spec=MeanReversionSpec()):
    unused_decision, opened, unused_close = _validate_context(context, 21)
    if _utc(context.bars[0].event_start) != opened:
        raise StrategyError("VWAP session input does not start at the open")
    if (not isinstance(spec, MeanReversionSpec) or spec.expiry_minutes <= 0
            or _decimal(spec.minimum_deviation_bps, "minimum deviation") <= 0
            or _decimal(spec.atr_stop_fraction, "ATR stop fraction") <= 0):
        raise StrategyError("Mean Reversion specification is invalid")
    gated = _gated(context, "MEAN_REVERSION_LONG_V1", spec.version, spec.expiry_minutes)
    if gated:
        return gated
    if context.regime_primary != "SIDEWAYS":
        return _signal(
            "MEAN_REVERSION_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("SIDEWAYS_REGIME_REQUIRED",), expiry_minutes=spec.expiry_minutes,
        )
    vwap, atr = _vwap_and_atr(context.bars)
    latest = context.bars[-1]
    opened = _decimal(latest.open, "open")
    close, low = _decimal(latest.close, "close"), _decimal(latest.low, "low")
    deviation = (vwap / close - Decimal(1)) * Decimal(10_000)
    if (close >= vwap or close <= opened
            or deviation < _decimal(spec.minimum_deviation_bps, "minimum deviation")):
        return _signal(
            "MEAN_REVERSION_LONG_V1", spec.version, context, SignalStatus.NO_TRADE,
            ("NO_BULLISH_DEVIATION_SETUP",), expiry_minutes=spec.expiry_minutes,
        )
    stop = low - atr * _decimal(spec.atr_stop_fraction, "ATR stop fraction")
    if stop <= 0:
        raise StrategyError("mean-reversion stop is not positive")
    return _signal(
        "MEAN_REVERSION_LONG_V1", spec.version, context, SignalStatus.CANDIDATE,
        ("SIDEWAYS_REGIME", "BELOW_VWAP", "BULLISH_REVERSAL_BAR"),
        close, stop, vwap, spec.expiry_minutes,
    )


def validate_signal(signal):
    if not isinstance(signal, StrategySignal) or signal.schema_version != SIGNAL_SCHEMA:
        raise StrategyError("unsupported strategy signal")
    projection = {field: getattr(signal, field) for field in signal._fields[:-1]}
    if signal.signal_hash != _hash(projection):
        raise StrategyError("strategy signal hash mismatch")
    decision, expires = _utc(signal.decision_at), _utc(signal.expires_at)
    if (signal.side != "LONG" or decision is None or expires is None
            or expires <= decision or not all(_is_hash(value) for value in (
                signal.market_snapshot_hash, signal.feature_vector_hash,
                signal.regime_result_hash))):
        raise StrategyError("strategy signal identity is invalid")
    if signal.status == SignalStatus.CANDIDATE:
        entry, stop, target = map(
            _decimal, (signal.entry_price, signal.stop_price, signal.target_price),
            ("entry", "stop", "target"),
        )
        if not stop < entry < target:
            raise StrategyError("candidate signal price geometry is invalid")
    elif signal.status == SignalStatus.NO_TRADE:
        if any(value is not None for value in (
                signal.entry_price, signal.stop_price, signal.target_price)):
            raise StrategyError("NO_TRADE contains executable prices")
    else:
        raise StrategyError("signal status is invalid")
    return True
