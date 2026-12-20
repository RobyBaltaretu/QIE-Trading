#!/usr/bin/env python3
"""Point-in-time data contracts and fail-closed validation for QIE research."""

import datetime
import hashlib
import json
import math
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import Enum
from typing import NamedTuple


MARKET_SNAPSHOT_SCHEMA = "qie.market-data-snapshot.v1"
UNIVERSE_SNAPSHOT_SCHEMA = "qie.universe-snapshot.v1"
FX_SCHEMA = "qie.fx-rate.v1"


class PointInTimeError(ValueError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class DataReason(str, Enum):
    SCHEMA_INVALID = "SCHEMA_INVALID"
    TIMESTAMP_INVALID = "TIMESTAMP_INVALID"
    FUTURE_DATA = "FUTURE_DATA"
    SOURCE_INVALID = "SOURCE_INVALID"
    NUMERIC_INVALID = "NUMERIC_INVALID"
    SYMBOL_MISMATCH = "SYMBOL_MISMATCH"
    FEED_MISMATCH = "FEED_MISMATCH"
    DUPLICATE_DATA = "DUPLICATE_DATA"
    DATA_REORDERED = "DATA_REORDERED"
    DATA_INCOMPLETE = "DATA_INCOMPLETE"
    DATA_STALE = "DATA_STALE"
    CORPORATE_ACTION_UNRESOLVED = "CORPORATE_ACTION_UNRESOLVED"
    FX_INVALID = "FX_INVALID"


class SourceRecord(NamedTuple):
    provider: str
    dataset_id: str
    feed: str
    retrieved_at: datetime.datetime
    source_uri: str
    content_hash: str
    license_label: str


class MarketBar(NamedTuple):
    symbol: str
    venue: str
    feed: str
    timeframe_seconds: int
    event_start: datetime.datetime
    event_end: datetime.datetime
    available_at: datetime.datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    trade_count: int
    price_basis: str
    corporate_action_version: str


class MarketDataSnapshot(NamedTuple):
    schema_version: str
    snapshot_id: str
    symbol: str
    decision_at: datetime.datetime
    feed: str
    timeframe_seconds: int
    bars: tuple
    bars_hash: str
    source: SourceRecord
    universe_snapshot_id: str


class UniverseCandidate(NamedTuple):
    symbol: str
    as_of: datetime.datetime
    asset_type: str
    sector: str
    active: bool
    tradable: bool
    fractionable: bool
    price_usd: float
    history_sessions: int
    median_dollar_volume_usd: float
    median_spread_bps: float
    leveraged_or_inverse: bool
    corporate_action_clear: bool


class UniverseSnapshot(NamedTuple):
    schema_version: str
    snapshot_id: str
    decision_at: datetime.datetime
    candidates: tuple
    candidate_hash: str
    selected_symbols: tuple
    policy_hash: str


class FxRate(NamedTuple):
    schema_version: str
    base_currency: str
    quote_currency: str
    event_at: datetime.datetime
    available_at: datetime.datetime
    quote_per_base: str
    source_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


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


def canonical_hash(value):
    encoded = json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _finite(value, minimum=None, strict=False):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        return False
    if minimum is None:
        return True
    return value > minimum if strict else value >= minimum


def validate_source(source):
    if not isinstance(source, SourceRecord):
        raise PointInTimeError(DataReason.SOURCE_INVALID, "source record is missing")
    if not all(str(value).strip() for value in (
            source.provider, source.dataset_id, source.feed, source.source_uri,
            source.license_label)):
        raise PointInTimeError(DataReason.SOURCE_INVALID, "source fields are incomplete")
    if _utc(source.retrieved_at) is None or not _is_hash(source.content_hash):
        raise PointInTimeError(DataReason.SOURCE_INVALID, "source timestamp or hash is invalid")
    return True


def _validate_bar(bar, decision_at, expected_symbol, expected_feed, expected_timeframe):
    if not isinstance(bar, MarketBar):
        raise PointInTimeError(DataReason.SCHEMA_INVALID, "market bar has the wrong type")
    symbol = str(bar.symbol).strip().upper()
    if symbol != expected_symbol:
        raise PointInTimeError(DataReason.SYMBOL_MISMATCH, "bar symbol does not match snapshot")
    if bar.feed != expected_feed:
        raise PointInTimeError(DataReason.FEED_MISMATCH, "bar feed does not match snapshot")
    if bar.timeframe_seconds != expected_timeframe or not isinstance(bar.timeframe_seconds, int):
        raise PointInTimeError(DataReason.DATA_INCOMPLETE, "bar timeframe does not match snapshot")
    start, end, available = map(_utc, (bar.event_start, bar.event_end, bar.available_at))
    if start is None or end is None or available is None or not start < end:
        raise PointInTimeError(DataReason.TIMESTAMP_INVALID, "bar timestamps are invalid")
    if (end - start).total_seconds() != expected_timeframe:
        raise PointInTimeError(DataReason.DATA_INCOMPLETE, "bar duration is incomplete")
    if available < end:
        raise PointInTimeError(DataReason.TIMESTAMP_INVALID, "bar was available before it ended")
    if available > decision_at:
        raise PointInTimeError(DataReason.FUTURE_DATA, "bar was not available at decision time")
    prices = (bar.open, bar.high, bar.low, bar.close)
    if (not all(_finite(value, 0, strict=True) for value in prices)
            or not _finite(bar.volume, 0)
            or not isinstance(bar.trade_count, int) or isinstance(bar.trade_count, bool)
            or bar.trade_count < 0):
        raise PointInTimeError(DataReason.NUMERIC_INVALID, "bar values are invalid")
    if bar.high < max(bar.open, bar.close, bar.low) or bar.low > min(bar.open, bar.close, bar.high):
        raise PointInTimeError(DataReason.NUMERIC_INVALID, "bar OHLC geometry is invalid")
    if bar.price_basis != "RAW" or not str(bar.corporate_action_version).strip():
        raise PointInTimeError(
            DataReason.CORPORATE_ACTION_UNRESOLVED,
            "execution bars require raw prices and a corporate-action version",
        )


def build_market_snapshot(snapshot_id, bars, source, decision_at, universe_snapshot_id,
                          required_bars=1, max_age_seconds=None):
    decision_at = _utc(decision_at)
    bars = tuple(bars)
    if decision_at is None:
        raise PointInTimeError(DataReason.TIMESTAMP_INVALID, "decision time must be timezone-aware")
    if not str(snapshot_id).strip() or not str(universe_snapshot_id).strip():
        raise PointInTimeError(DataReason.SCHEMA_INVALID, "snapshot identifiers are required")
    if not isinstance(required_bars, int) or isinstance(required_bars, bool) or required_bars <= 0:
        raise PointInTimeError(DataReason.SCHEMA_INVALID, "required bar count is invalid")
    if len(bars) < required_bars:
        raise PointInTimeError(DataReason.DATA_INCOMPLETE, "required bars are missing")
    validate_source(source)
    first = bars[0]
    symbol = str(getattr(first, "symbol", "")).strip().upper()
    feed = getattr(first, "feed", None)
    timeframe = getattr(first, "timeframe_seconds", None)
    if not symbol or not feed or not isinstance(timeframe, int):
        raise PointInTimeError(DataReason.SCHEMA_INVALID, "bar identity is incomplete")
    if source.feed != feed:
        raise PointInTimeError(DataReason.FEED_MISMATCH, "source and bars use different feeds")
    previous_start = None
    previous_end = None
    for bar in bars:
        _validate_bar(bar, decision_at, symbol, feed, timeframe)
        start = _utc(bar.event_start)
        if previous_start is not None and start <= previous_start:
            reason = DataReason.DUPLICATE_DATA if start == previous_start else DataReason.DATA_REORDERED
            raise PointInTimeError(reason, "bars are duplicate or reordered")
        if previous_end is not None and start != previous_end:
            raise PointInTimeError(DataReason.DATA_INCOMPLETE, "bars are not contiguous")
        previous_start, previous_end = start, _utc(bar.event_end)
    if max_age_seconds is not None:
        if not _finite(max_age_seconds, 0, strict=True):
            raise PointInTimeError(DataReason.SCHEMA_INVALID, "max age is invalid")
        age = (decision_at - _utc(bars[-1].available_at)).total_seconds()
        if age > max_age_seconds:
            raise PointInTimeError(DataReason.DATA_STALE, "latest bar is stale")
    bars_hash = canonical_hash(bars)
    return MarketDataSnapshot(
        MARKET_SNAPSHOT_SCHEMA, str(snapshot_id), symbol, decision_at, feed,
        timeframe, bars, bars_hash, source, str(universe_snapshot_id),
    )


def validate_market_snapshot(snapshot, decision_at=None):
    if not isinstance(snapshot, MarketDataSnapshot) or snapshot.schema_version != MARKET_SNAPSHOT_SCHEMA:
        raise PointInTimeError(DataReason.SCHEMA_INVALID, "unsupported market snapshot")
    if snapshot.bars_hash != canonical_hash(snapshot.bars):
        raise PointInTimeError(DataReason.SOURCE_INVALID, "market snapshot hash mismatch")
    rebuilt = build_market_snapshot(
        snapshot.snapshot_id,
        snapshot.bars,
        snapshot.source,
        snapshot.decision_at if decision_at is None else decision_at,
        snapshot.universe_snapshot_id,
        required_bars=len(snapshot.bars),
    )
    if (rebuilt.symbol, rebuilt.feed, rebuilt.timeframe_seconds) != (
            snapshot.symbol, snapshot.feed, snapshot.timeframe_seconds):
        raise PointInTimeError(DataReason.SCHEMA_INVALID, "snapshot projection mismatch")
    return True


def select_universe(candidates, decision_at, universe_policy):
    decision_at = _utc(decision_at)
    candidates = tuple(candidates)
    if decision_at is None:
        raise PointInTimeError(DataReason.TIMESTAMP_INVALID, "universe decision time is invalid")
    symbols = []
    eligible = []
    for candidate in candidates:
        if not isinstance(candidate, UniverseCandidate):
            raise PointInTimeError(DataReason.SCHEMA_INVALID, "universe candidate type is invalid")
        if not all(type(flag) is bool for flag in (
                candidate.active, candidate.tradable, candidate.fractionable,
                candidate.leveraged_or_inverse, candidate.corporate_action_clear)):
            raise PointInTimeError(DataReason.SCHEMA_INVALID, "invalid asset flags")
        symbol = str(candidate.symbol).strip().upper()
        if not symbol or symbol in symbols:
            raise PointInTimeError(DataReason.DUPLICATE_DATA, "candidate symbol is missing or duplicate")
        symbols.append(symbol)
        as_of = _utc(candidate.as_of)
        if as_of is None:
            raise PointInTimeError(DataReason.TIMESTAMP_INVALID, "candidate as-of is invalid")
        if as_of > decision_at:
            raise PointInTimeError(DataReason.FUTURE_DATA, "candidate uses future information")
        numerics = (
            (candidate.price_usd, 0, True),
            (candidate.median_dollar_volume_usd, 0, False),
            (candidate.median_spread_bps, 0, False),
        )
        if (any(not _finite(value, floor, strict) for value, floor, strict in numerics)
                or not isinstance(candidate.history_sessions, int)
                or isinstance(candidate.history_sessions, bool)
                or candidate.history_sessions < 0):
            raise PointInTimeError(DataReason.NUMERIC_INVALID, "candidate metrics are invalid")
        accepted = (
            candidate.asset_type in {"STOCK", "ETF"}
            and bool(str(candidate.sector).strip())
            and (candidate.active or not universe_policy.require_active)
            and (candidate.tradable or not universe_policy.require_tradable)
            and (candidate.fractionable or not universe_policy.require_fractionable)
            and universe_policy.min_price_usd <= candidate.price_usd <= universe_policy.max_price_usd
            and candidate.history_sessions >= universe_policy.min_history_sessions
            and candidate.median_dollar_volume_usd >= universe_policy.min_median_dollar_volume_usd
            and 0 < candidate.median_spread_bps <= universe_policy.max_median_spread_bps
            and (universe_policy.allow_leveraged_or_inverse or not candidate.leveraged_or_inverse)
            and candidate.corporate_action_clear
        )
        if accepted:
            eligible.append(candidate._replace(symbol=symbol, as_of=as_of))
    eligible.sort(key=lambda item: (
        -item.median_dollar_volume_usd, item.median_spread_bps, item.symbol,
    ))
    selected = tuple(item.symbol for item in eligible[:universe_policy.max_symbols])
    candidate_hash = canonical_hash(candidates)
    policy_hash = canonical_hash((universe_policy, universe_policy.max_price_usd))
    snapshot_id = canonical_hash({
        "decision_at": decision_at,
        "candidate_hash": candidate_hash,
        "policy_hash": policy_hash,
        "selected_symbols": selected,
    })
    return UniverseSnapshot(
        UNIVERSE_SNAPSHOT_SCHEMA, snapshot_id, decision_at, candidates,
        candidate_hash, selected, policy_hash,
    )


def validate_fx_rate(rate, decision_at):
    decision_at = _utc(decision_at)
    if not isinstance(rate, FxRate) or rate.schema_version != FX_SCHEMA:
        raise PointInTimeError(DataReason.FX_INVALID, "unsupported FX rate")
    event_at, available_at = _utc(rate.event_at), _utc(rate.available_at)
    if decision_at is None or event_at is None or available_at is None or available_at < event_at:
        raise PointInTimeError(DataReason.FX_INVALID, "FX timestamps are invalid")
    if available_at > decision_at:
        raise PointInTimeError(DataReason.FUTURE_DATA, "FX rate was not available at decision time")
    if rate.base_currency != "USD" or rate.quote_currency != "EUR" or not _is_hash(rate.source_hash):
        raise PointInTimeError(DataReason.FX_INVALID, "FX identity or source is invalid")
    try:
        value = Decimal(rate.quote_per_base)
    except (InvalidOperation, TypeError) as exc:
        raise PointInTimeError(DataReason.FX_INVALID, "FX value is invalid") from exc
    if not value.is_finite() or value <= 0:
        raise PointInTimeError(DataReason.FX_INVALID, "FX value is not positive and finite")
    return value


def usd_to_eur_minor(usd_amount, rate, decision_at):
    fx = validate_fx_rate(rate, decision_at)
    try:
        amount = Decimal(str(usd_amount))
    except (InvalidOperation, TypeError) as exc:
        raise PointInTimeError(DataReason.NUMERIC_INVALID, "USD amount is invalid") from exc
    if not amount.is_finite() or amount < 0:
        raise PointInTimeError(DataReason.NUMERIC_INVALID, "USD amount is not finite and positive")
    return int((amount * fx * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
