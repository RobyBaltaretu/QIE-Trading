#!/usr/bin/env python3
"""Evidence-bound initial-universe selection for QIE."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import NamedTuple


SCHEMA = "qie.universe-snapshot.v2"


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
    ceiling_usd: str
    fx_source_hash: object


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
    """Static research screen. Per-session eligibility requires select_at_open."""
    return _select(assets, liquidity, policy, created_at, Decimal(policy.max_price_usd), None)


def select_at_open(assets, liquidity, opened, observed_at, fx_snapshot, fx_module, policy_module):
    """The input batch must be observed before this session and bound to its FX."""
    if (not all(isinstance(t, datetime.datetime) and t.utcoffset() is not None
                for t in (opened, observed_at)) or observed_at > opened
            or observed_at.astimezone(datetime.timezone.utc).date()
            != opened.astimezone(datetime.timezone.utc).date()):
        raise UniverseError("session evidence is unavailable or from another day")
    rate = fx_module.rate_at(fx_snapshot, opened)
    policy = policy_module.DEFAULT_POLICY.universe
    ceiling = min(Decimal(policy.max_price_usd),
                  Decimal(policy_module.SYMBOL_MINOR) / 100 / Decimal(rate.quote_per_base))
    return _select(assets, liquidity, policy, opened,
                   ceiling.quantize(Decimal("0.01"), rounding=ROUND_DOWN), rate.source_hash,
                   observed_at, symbol_minor=policy_module.SYMBOL_MINOR)


def _select(assets, liquidity, policy, created_at, ceiling, fx_source, observed_at=None, *, symbol_minor=None):
    assets, liquidity = tuple(assets), tuple(liquidity)
    if (not isinstance(created_at, datetime.datetime) or created_at.tzinfo is None
            or created_at.utcoffset() is None):
        raise UniverseError("universe timestamp must be timezone-aware")
    by_metric = {item.symbol: item for item in liquidity
                 if isinstance(item, LiquidityEvidence)}
    if len(by_metric) != len(liquidity):
        raise UniverseError("liquidity evidence is duplicated or invalid")
    included, exclusions, seen = [], [], set()
    for asset in assets:
        if (not isinstance(asset, AssetEvidence) or not asset.symbol or asset.symbol in seen
                or not all(type(v) is bool for v in (asset.active, asset.tradable,
                           asset.fractionable, asset.leveraged_or_inverse))):
            raise UniverseError("asset evidence is invalid")
        seen.add(asset.symbol)
        metric = by_metric.get(asset.symbol)
        reasons = []
        if asset.asset_class not in {"us_equity", "US_EQUITY"}:
            reasons.append("ASSET_CLASS")
        if asset.exchange not in {"NYSE", "NASDAQ", "ARCA", "AMEX", "BATS"}:
            reasons.append("EXCHANGE")
        if not asset.active or not asset.tradable or (policy.require_fractionable and not asset.fractionable):
            reasons.append("BROKER_FLAGS")
        if asset.leveraged_or_inverse:
            reasons.append("LEVERAGED_OR_INVERSE")
        if metric is None:
            reasons.append("LIQUIDITY_MISSING")
        else:
            if metric.sessions < policy.min_history_sessions:
                reasons.append("HISTORY")
            price = _decimal(metric.last_price_usd, "price")
            if price < Decimal(str(policy.min_price_usd)):
                reasons.append("PRICE")
            if price > ceiling:
                reasons.append("PRICE_MAX")
            if (_decimal(metric.median_dollar_volume_usd, "dollar volume")
                    < Decimal(str(policy.min_median_dollar_volume_usd))):
                reasons.append("DOLLAR_VOLUME")
            if not 0 < _decimal(metric.median_spread_bps, "spread") <= Decimal(str(policy.max_median_spread_bps)):
                reasons.append("SPREAD")
        if reasons:
            exclusions.append((asset.symbol, tuple(reasons)))
        else:
            included.append((asset, metric))
    included.sort(key=lambda pair: (
        -_decimal(pair[1].median_dollar_volume_usd, "dollar volume"),
        _decimal(pair[1].median_spread_bps, "spread"), pair[0].symbol,
    ))
    exclusions.extend((asset.symbol, ("RANK_LIMIT",)) for asset, _ in included[policy.max_symbols:])
    included = tuple(included[:policy.max_symbols])
    symbols = tuple(pair[0].symbol for pair in included)
    policy_inputs = (policy, str(ceiling))
    if symbol_minor is not None:
        policy_inputs += (symbol_minor,)
    policy_hash = _hash(policy_inputs)
    projection = (SCHEMA, created_at.astimezone(datetime.timezone.utc), symbols,
                  included, tuple(sorted(exclusions)), policy_hash, fx_source, observed_at,
                  sorted(assets), sorted(liquidity))
    return UniverseSnapshot(
        SCHEMA, projection[1], symbols, included, tuple(sorted(exclusions)),
        policy_hash, _hash(projection), str(ceiling), fx_source,
    )
