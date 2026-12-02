#!/usr/bin/env python3
"""Evidence-bound initial-universe selection for QIE."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


SCHEMA = "qie.universe-snapshot.v1"


class UniverseError(ValueError):
    pass


class AssetEvidence(NamedTuple):
    symbol: str
    asset_class: str
    exchange: str
    active: bool
    tradable: bool
    fractionable: bool
    shortable: bool
    leveraged_or_inverse: bool
    sector: str
    source_hash: str


class LiquidityEvidence(NamedTuple):
    symbol: str
    sessions: int
    last_price_usd: str
    median_dollar_volume_usd: str
    median_spread_bps: str
    dataset_hash: str


class UniverseSnapshot(NamedTuple):
    schema_version: str
    created_at: datetime.datetime
    symbols: tuple
    included: tuple
    exclusions: tuple
    policy_hash: str
    snapshot_hash: str


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise UniverseError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise UniverseError("%s is not finite" % name)
    return result


def _hash(value):
    def convert(item):
        if isinstance(item, datetime.datetime):
            return item.isoformat()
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


def select(assets, liquidity, policy, created_at):
    assets, liquidity = tuple(assets), tuple(liquidity)
    if (not isinstance(created_at, datetime.datetime) or created_at.tzinfo is None
            or created_at.utcoffset() is None):
        raise UniverseError("universe timestamp must be timezone-aware")
    by_metric = {item.symbol: item for item in liquidity
                 if isinstance(item, LiquidityEvidence)}
    if len(by_metric) != len(liquidity):
        raise UniverseError("liquidity evidence is duplicated or invalid")
    included, exclusions = [], []
    for asset in assets:
        if not isinstance(asset, AssetEvidence) or not asset.symbol:
            raise UniverseError("asset evidence is invalid")
        metric = by_metric.get(asset.symbol)
        reasons = []
        if asset.asset_class not in {"us_equity", "US_EQUITY"}:
            reasons.append("ASSET_CLASS")
        if asset.exchange not in {"NYSE", "NASDAQ", "ARCA", "AMEX", "BATS"}:
            reasons.append("EXCHANGE")
        if not asset.active or not asset.tradable or not asset.fractionable:
            reasons.append("BROKER_FLAGS")
        if asset.leveraged_or_inverse:
            reasons.append("LEVERAGED_OR_INVERSE")
        if metric is None:
            reasons.append("LIQUIDITY_MISSING")
        else:
            if metric.sessions < policy.min_history_sessions:
                reasons.append("HISTORY")
            if _decimal(metric.last_price_usd, "price") < Decimal(str(policy.min_price_usd)):
                reasons.append("PRICE")
            if (_decimal(metric.median_dollar_volume_usd, "dollar volume")
                    < Decimal(str(policy.min_median_dollar_volume_usd))):
                reasons.append("DOLLAR_VOLUME")
            if (_decimal(metric.median_spread_bps, "spread")
                    > Decimal(str(policy.max_median_spread_bps))):
                reasons.append("SPREAD")
        if reasons:
            exclusions.append((asset.symbol, tuple(reasons)))
        else:
            included.append((asset, metric))
    included.sort(key=lambda pair: (
        -_decimal(pair[1].median_dollar_volume_usd, "dollar volume"),
        _decimal(pair[1].median_spread_bps, "spread"), pair[0].symbol,
    ))
    included = tuple(included[:policy.max_symbols])
    symbols = tuple(pair[0].symbol for pair in included)
    policy_hash = _hash(policy)
    projection = (SCHEMA, created_at.astimezone(datetime.timezone.utc), symbols,
                  included, tuple(sorted(exclusions)), policy_hash)
    return UniverseSnapshot(
        SCHEMA, projection[1], symbols, included, tuple(sorted(exclusions)),
        policy_hash, _hash(projection),
    )
