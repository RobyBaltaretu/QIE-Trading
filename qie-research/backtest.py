#!/usr/bin/env python3
"""Deterministic, cost-aware single-trade replay core for QIE research.

This module validates execution mechanics. It does not generate signals and its
results are not evidence that a strategy is profitable.
"""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_UP
from enum import Enum
from typing import NamedTuple


REPLAY_SCHEMA = "qie.replay-dataset.v1"
PLAN_SCHEMA = "qie.trade-plan.v2"
RESEARCH_ONLY = "RESEARCH_ONLY"


class BacktestError(ValueError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class ReplayOutcome(str, Enum):
    COMPLETED = "COMPLETED"
    ABSTAIN = "ABSTAIN"


class ReplayReason(str, Enum):
    TARGET = "TARGET"
    STOP = "STOP"
    FLAT_BY = "FLAT_BY"
    MODE_NOT_ALLOWED = "MODE_NOT_ALLOWED"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    DATA_INVALID = "DATA_INVALID"
    DATA_INCOMPLETE = "DATA_INCOMPLETE"
    HASH_MISMATCH = "HASH_MISMATCH"
    PLAN_INVALID = "PLAN_INVALID"
    SYMBOL_MISMATCH = "SYMBOL_MISMATCH"
    NO_ENTRY = "NO_ENTRY"
    INSUFFICIENT_RISK_BUDGET = "INSUFFICIENT_RISK_BUDGET"
    INSUFFICIENT_NOTIONAL = "INSUFFICIENT_NOTIONAL"


class CostModel(NamedTuple):
    commission_bps_per_side: str
    half_spread_bps_per_side: str
    slippage_bps_per_side: str
    regulatory_bps_on_exit: str
    fixed_fee_per_order: str


class ExecutionAssumptions(NamedTuple):
    signal_latency_seconds: float
    fractional_precision: int
    minimum_notional: str
    same_bar_priority: str = "STOP_FIRST"


class TradePlan(NamedTuple):
    schema_version: str
    signal_id: str
    mode: str
    symbol: str
    side: str
    decision_at: datetime.datetime
    entry_valid_until: datetime.datetime
    stop_price: str
    target_price: str
    risk_budget_quote: str
    max_notional_quote: str
    market_snapshot_hash: str
    entry_limit: object = None
    flat_by: object = None


class ReplayDataset(NamedTuple):
    schema_version: str
    dataset_id: str
    as_of: datetime.datetime
    symbol: str
    feed: str
    timeframe_seconds: int
    bars: tuple
    bars_hash: str
    source_hash: str
    market_snapshot_hash: str


class CostBreakdown(NamedTuple):
    commission: Decimal
    spread: Decimal
    slippage: Decimal
    regulatory: Decimal
    fixed: Decimal
    total: Decimal


class TradeResult(NamedTuple):
    outcome: ReplayOutcome
    reason: ReplayReason
    signal_id: str
    entry_at: object
    exit_at: object
    entry_reference: object
    exit_reference: object
    quantity: Decimal
    gross_pnl: Decimal
    costs: CostBreakdown
    net_pnl: Decimal
    initial_risk: Decimal
    net_r_multiple: object
    bars_evaluated: int


ZERO_COSTS = CostBreakdown(*(Decimal("0") for unused in range(6)))


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _decimal(value, name, minimum=None, strict=False):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "%s is not decimal" % name) from exc
    if not result.is_finite():
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "%s is not finite" % name)
    if minimum is not None:
        valid = result > minimum if strict else result >= minimum
        if not valid:
            raise BacktestError(ReplayReason.SCHEMA_INVALID, "%s is below its minimum" % name)
    return result


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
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
    payload = json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _bar_time(bar, field):
    value = _utc(getattr(bar, field, None))
    if value is None:
        raise BacktestError(ReplayReason.DATA_INVALID, "bar %s is invalid" % field)
    return value


def _validate_bar(bar, symbol, feed, timeframe, as_of):
    if str(getattr(bar, "symbol", "")).strip().upper() != symbol:
        raise BacktestError(ReplayReason.SYMBOL_MISMATCH, "bar symbol mismatch")
    if getattr(bar, "feed", None) != feed:
        raise BacktestError(ReplayReason.DATA_INVALID, "bar feed mismatch")
    if getattr(bar, "timeframe_seconds", None) != timeframe:
        raise BacktestError(ReplayReason.DATA_INCOMPLETE, "bar timeframe mismatch")
    start = _bar_time(bar, "event_start")
    end = _bar_time(bar, "event_end")
    available = _bar_time(bar, "available_at")
    if not start < end or (end - start).total_seconds() != timeframe:
        raise BacktestError(ReplayReason.DATA_INCOMPLETE, "bar duration is invalid")
    if available < end or available > as_of:
        raise BacktestError(ReplayReason.DATA_INVALID, "bar availability is invalid")
    prices = tuple(_decimal(getattr(bar, field, None), field, Decimal("0"), strict=True)
                   for field in ("open", "high", "low", "close"))
    open_price, high, low, close = prices
    if high < max(open_price, low, close) or low > min(open_price, high, close):
        raise BacktestError(ReplayReason.DATA_INVALID, "bar OHLC geometry is invalid")
    _decimal(getattr(bar, "volume", None), "volume", Decimal("0"))
    if getattr(bar, "price_basis", None) != "RAW":
        raise BacktestError(ReplayReason.DATA_INVALID, "execution replay requires raw bars")
    return start, end


def build_replay_dataset(dataset_id, bars, as_of, source_hash, market_snapshot_hash):
    bars = tuple(bars)
    as_of = _utc(as_of)
    if (as_of is None or not str(dataset_id).strip() or not _is_hash(source_hash)
            or not _is_hash(market_snapshot_hash) or not bars):
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "replay dataset identity is invalid")
    symbol = str(getattr(bars[0], "symbol", "")).strip().upper()
    feed = getattr(bars[0], "feed", None)
    timeframe = getattr(bars[0], "timeframe_seconds", None)
    if not symbol or not feed or not isinstance(timeframe, int) or isinstance(timeframe, bool) or timeframe <= 0:
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "replay bar identity is invalid")
    previous_start = None
    previous_end = None
    for bar in bars:
        start, end = _validate_bar(bar, symbol, feed, timeframe, as_of)
        if previous_start is not None and start <= previous_start:
            raise BacktestError(ReplayReason.DATA_INVALID, "replay bars are duplicate or reordered")
        if previous_end is not None and start != previous_end:
            raise BacktestError(ReplayReason.DATA_INCOMPLETE, "replay bars are not contiguous")
        previous_start, previous_end = start, end
    return ReplayDataset(
        REPLAY_SCHEMA, str(dataset_id), as_of, symbol, feed, timeframe,
        bars, canonical_hash(bars), source_hash, market_snapshot_hash,
    )


def validate_replay_dataset(dataset):
    if not isinstance(dataset, ReplayDataset) or dataset.schema_version != REPLAY_SCHEMA:
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "unsupported replay dataset")
    if dataset.bars_hash != canonical_hash(dataset.bars):
        raise BacktestError(ReplayReason.HASH_MISMATCH, "replay dataset hash mismatch")
    rebuilt = build_replay_dataset(
        dataset.dataset_id, dataset.bars, dataset.as_of, dataset.source_hash,
        dataset.market_snapshot_hash,
    )
    if (rebuilt.symbol, rebuilt.feed, rebuilt.timeframe_seconds) != (
            dataset.symbol, dataset.feed, dataset.timeframe_seconds):
        raise BacktestError(ReplayReason.DATA_INVALID, "replay projection mismatch")
    return True


def _validate_plan(plan, dataset, assumptions, costs):
    if not isinstance(plan, TradePlan) or plan.schema_version != PLAN_SCHEMA:
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "unsupported trade plan")
    if plan.mode != RESEARCH_ONLY:
        raise BacktestError(ReplayReason.MODE_NOT_ALLOWED, "only research replay is allowed")
    if plan.side != "LONG":
        raise BacktestError(ReplayReason.PLAN_INVALID, "initial policy is long-only")
    if str(plan.symbol).strip().upper() != dataset.symbol:
        raise BacktestError(ReplayReason.SYMBOL_MISMATCH, "plan and dataset symbols differ")
    decision, entry_valid_until, exit_by = (
        _utc(plan.decision_at), _utc(plan.entry_valid_until), _utc(plan.flat_by))
    if (decision is None or entry_valid_until is None or exit_by is None
            or decision >= entry_valid_until or decision >= exit_by
            or entry_valid_until > dataset.as_of or exit_by > dataset.as_of):
        raise BacktestError(ReplayReason.PLAN_INVALID, "plan timeline is invalid")
    if not str(plan.signal_id).strip() or not _is_hash(plan.market_snapshot_hash):
        raise BacktestError(ReplayReason.PLAN_INVALID, "plan provenance is invalid")
    if plan.market_snapshot_hash != dataset.market_snapshot_hash:
        raise BacktestError(ReplayReason.HASH_MISMATCH, "plan snapshot is not bound to replay case")
    stop = _decimal(plan.stop_price, "stop_price", Decimal("0"), strict=True)
    target = _decimal(plan.target_price, "target_price", Decimal("0"), strict=True)
    risk_budget = _decimal(plan.risk_budget_quote, "risk_budget_quote", Decimal("0"), strict=True)
    max_notional = _decimal(plan.max_notional_quote, "max_notional_quote", Decimal("0"), strict=True)
    latency = _decimal(assumptions.signal_latency_seconds, "signal_latency_seconds", Decimal("0"), strict=True)
    if (not isinstance(assumptions.fractional_precision, int)
            or isinstance(assumptions.fractional_precision, bool)
            or not 0 <= assumptions.fractional_precision <= 9
            or assumptions.same_bar_priority != "STOP_FIRST"):
        raise BacktestError(ReplayReason.SCHEMA_INVALID, "execution assumptions are invalid")
    minimum_notional = _decimal(
        assumptions.minimum_notional, "minimum_notional", Decimal("0"), strict=True,
    )
    rates = tuple(_decimal(value, "cost", Decimal("0")) for value in costs)
    return (decision, entry_valid_until, exit_by, stop, target, risk_budget,
            max_notional, latency, minimum_notional, rates)


class OneShareCosts(CostModel):
    """Research assumptions, not an observed broker fee schedule."""
    __slots__ = ()


def measured_costs(spread_bps):
    spread = _decimal(spread_bps, "measured spread", Decimal("0"), strict=True)
    return OneShareCosts("0", str(spread / 2), "2", "0.03", "0.01")


def _cost_breakdown(entry, exit_price, quantity, costs):
    commission_bps = _decimal(costs.commission_bps_per_side, "commission", Decimal("0"))
    spread_bps = _decimal(costs.half_spread_bps_per_side, "spread", Decimal("0"))
    slippage_bps = _decimal(costs.slippage_bps_per_side, "slippage", Decimal("0"))
    regulatory_bps = _decimal(costs.regulatory_bps_on_exit, "regulatory", Decimal("0"))
    fixed_fee = _decimal(costs.fixed_fee_per_order, "fixed_fee", Decimal("0"))
    basis = Decimal("10000")
    entry_notional = entry * quantity
    exit_notional = exit_price * quantity
    both = entry_notional + exit_notional
    commission = both * commission_bps / basis
    spread = both * spread_bps / basis
    slippage = both * slippage_bps / basis
    regulatory = exit_notional * regulatory_bps / basis
    fixed = fixed_fee * Decimal("2")
    if isinstance(costs, OneShareCosts):
        half_tick = Decimal("0.005")
        spread = quantity * sum(max(half_tick, price * spread_bps / basis)
                                for price in (entry, exit_price))
        regulatory = regulatory.quantize(Decimal("0.01"), rounding=ROUND_UP)
    total = commission + spread + slippage + regulatory + fixed
    return CostBreakdown(commission, spread, slippage, regulatory, fixed, total)


def _abstain(plan, reason, bars_evaluated=0):
    return TradeResult(
        ReplayOutcome.ABSTAIN, reason, getattr(plan, "signal_id", ""),
        None, None, None, None, Decimal("0"), Decimal("0"), ZERO_COSTS,
        Decimal("0"), Decimal("0"), None, bars_evaluated,
    )


def simulate_trade(plan, dataset, costs, assumptions):
    validate_replay_dataset(dataset)
    (decision, entry_valid_until, exit_by, stop, target, risk_budget, max_notional, latency,
     minimum_notional, unused_rates) = _validate_plan(plan, dataset, assumptions, costs)
    earliest = decision + datetime.timedelta(seconds=float(latency))
    entry_limit = (_decimal(plan.entry_limit, "entry limit", Decimal("0"), strict=True)
                   if plan.entry_limit is not None else None)
    entry_index = None
    for index, bar in enumerate(dataset.bars):
        start = _bar_time(bar, "event_start")
        if (start >= earliest and start < entry_valid_until and start < exit_by
                and (entry_limit is None or Decimal(str(bar.low)) <= entry_limit)
                and (entry_limit is None or _bar_time(bar, "event_end") <= min(entry_valid_until, exit_by))):
            entry_index = index
            break
    if entry_index is None:
        return _abstain(plan, ReplayReason.NO_ENTRY)

    entry_bar = dataset.bars[entry_index]
    opening = _decimal(entry_bar.open, "entry", Decimal("0"), strict=True)
    entry = entry_limit if entry_limit is not None else opening
    intrabar = opening > entry
    entry_at = _bar_time(entry_bar, "event_end" if intrabar else "event_start")
    if not stop < entry < target:
        return _abstain(plan, ReplayReason.PLAN_INVALID)
    unit_price_risk = entry - stop
    projected_one_share = _cost_breakdown(entry, stop, Decimal("1"), costs)
    fixed = projected_one_share.fixed
    if risk_budget <= fixed:
        return _abstain(plan, ReplayReason.INSUFFICIENT_RISK_BUDGET)
    variable_risk = unit_price_risk + projected_one_share.total - fixed
    quantity_by_risk = (risk_budget - fixed) / variable_risk
    quantity_by_notional = max_notional / entry
    precision = Decimal("1").scaleb(-assumptions.fractional_precision)
    # The notional ceiling is not a target. The paper policy permits at most
    # one share, including on inexpensive instruments.
    quantity = min(Decimal("1"), quantity_by_risk, quantity_by_notional).quantize(
        precision, rounding=ROUND_DOWN,
    )
    if quantity <= 0:
        return _abstain(plan, ReplayReason.INSUFFICIENT_RISK_BUDGET)
    if entry * quantity < minimum_notional:
        return _abstain(plan, ReplayReason.INSUFFICIENT_NOTIONAL)

    bars_evaluated = 0
    exit_price = None
    exit_at = None
    reason = None
    for bar in dataset.bars[entry_index:]:
        start, end = _bar_time(bar, "event_start"), _bar_time(bar, "event_end")
        if start == exit_by:
            exit_price = _decimal(bar.open, "flat-by opening price", Decimal("0"), strict=True)
            exit_at = start
            reason = ReplayReason.FLAT_BY
            break
        if start > exit_by or end > exit_by:
            return _abstain(plan, ReplayReason.DATA_INCOMPLETE, bars_evaluated)
        bars_evaluated += 1
        open_price = _decimal(bar.open, "open", Decimal("0"), strict=True)
        high = _decimal(bar.high, "high", Decimal("0"), strict=True)
        low = _decimal(bar.low, "low", Decimal("0"), strict=True)
        stop_hit = low <= stop
        # A high may precede the touch. Only the close can prove a subsequent
        # target on this bar. A stop below the limit always has priority.
        if intrabar and bars_evaluated == 1:
            high = Decimal(str(bar.close))
        target_hit = high >= target
        if stop_hit:
            exit_price = min(stop, open_price)
            exit_at = _bar_time(bar, "event_start") if open_price <= stop else _bar_time(bar, "event_end")
            reason = ReplayReason.STOP
            break
        if target_hit:
            exit_price = target
            exit_at = _bar_time(bar, "event_end")
            reason = ReplayReason.TARGET
            break
    if exit_price is None:
        return _abstain(plan, ReplayReason.DATA_INCOMPLETE, bars_evaluated)

    breakdown = _cost_breakdown(entry, exit_price, quantity, costs)
    gross = (exit_price - entry) * quantity
    net = gross - breakdown.total
    initial_risk = unit_price_risk * quantity + _cost_breakdown(entry, stop, quantity, costs).total
    net_r = net / initial_risk if initial_risk > 0 else None
    return TradeResult(
        ReplayOutcome.COMPLETED, reason, plan.signal_id,
        entry_at, exit_at, entry, exit_price,
        quantity, gross, breakdown, net, initial_risk, net_r, bars_evaluated,
    )
