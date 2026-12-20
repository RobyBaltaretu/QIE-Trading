#!/usr/bin/env python3
"""Deterministic EUR risk sizing for long-only QIE research."""

from pathlib import Path
import importlib.util
import datetime
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP
from enum import Enum
from typing import NamedTuple


_policy_spec = importlib.util.spec_from_file_location(
    "qie_capital_policy", Path(__file__).resolve().parents[1] / "qie-research" / "policy.py")
policy = importlib.util.module_from_spec(_policy_spec)
_policy_spec.loader.exec_module(policy)


SIZING_SCHEMA = "qie.sizing-request.v2"
RESEARCH_ONLY = "RESEARCH_ONLY"
ROUND_TRIP_COST_FLOOR_MINOR = Decimal("5")
GAP_FRACTION_OF_STOP = Decimal("0.25")
MIN_GAP_TICKS = Decimal("2")
USD_TICK = Decimal("0.01")
FX_MAX_AGE = datetime.timedelta(hours=96)
FX_MIN_EUR_PER_USD = Decimal("0.5")
FX_MAX_EUR_PER_USD = Decimal("1.5")
MAX_USD_NOTIONAL_PER_SYMBOL = Decimal(policy.MAX_USD_NOTIONAL_PER_SYMBOL)


class SizingOutcome(str, Enum):
    SIZED_RESEARCH = "SIZED_RESEARCH"
    NO_TRADE = "NO_TRADE"
    BLOCK = "BLOCK"


class SizingReason(str, Enum):
    OK = "OK"
    MODE_NOT_ALLOWED = "MODE_NOT_ALLOWED"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    SIDE_NOT_ALLOWED = "SIDE_NOT_ALLOWED"
    FX_INVALID = "FX_INVALID"
    STOP_INVALID = "STOP_INVALID"
    UNKNOWN_RISK = "UNKNOWN_RISK"
    DAILY_LOSS_LIMIT = "DAILY_LOSS_LIMIT"
    WEEKLY_LOSS_LIMIT = "WEEKLY_LOSS_LIMIT"
    DRAWDOWN_PAUSE = "DRAWDOWN_PAUSE"
    HARD_DRAWDOWN_STOP = "HARD_DRAWDOWN_STOP"
    OPEN_RISK_LIMIT = "OPEN_RISK_LIMIT"
    POSITION_COUNT_LIMIT = "POSITION_COUNT_LIMIT"
    EXPOSURE_LIMIT = "EXPOSURE_LIMIT"
    BELOW_MINIMUM_NOTIONAL = "BELOW_MINIMUM_NOTIONAL"


class SizingRequest(NamedTuple):
    schema_version: str
    request_id: str
    mode: str
    symbol: str
    sector: str
    side: str
    decision_at: datetime.datetime
    entry_price_usd: str
    stop_price_usd: str
    current_open_risk_minor: object
    current_daily_loss_minor: object
    current_weekly_loss_minor: object
    current_drawdown_minor: object
    current_gross_exposure_minor: object
    current_symbol_exposure_minor: object
    current_sector_exposure_minor: object
    open_positions: object
    existing_symbol_position: bool


class SizingDecision(NamedTuple):
    outcome: SizingOutcome
    reason: SizingReason
    request_id: str
    symbol: str
    quantity: Decimal
    notional_usd: Decimal
    risk_minor: int
    binding_limit: object
    fx_source_hash: object


class SizingError(ValueError):
    pass


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _decimal(value, name, minimum=None, strict=False):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise SizingError("%s is not decimal" % name) from exc
    if not result.is_finite():
        raise SizingError("%s is not finite" % name)
    if minimum is not None:
        valid = result > minimum if strict else result >= minimum
        if not valid:
            raise SizingError("%s is below its minimum" % name)
    return result


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _minor_limit(capital_minor, basis_points):
    return capital_minor * basis_points // 10_000


def _empty(request, outcome, reason, binding=None, fx_hash=None):
    return SizingDecision(
        outcome, reason, getattr(request, "request_id", ""),
        str(getattr(request, "symbol", "")).strip().upper(), Decimal("0"),
        Decimal("0"), 0, binding, fx_hash,
    )


def _validate_fx(fx_rate, decision_at):
    event_at = _utc(getattr(fx_rate, "event_at", None))
    available_at = _utc(getattr(fx_rate, "available_at", None))
    if (getattr(fx_rate, "schema_version", None) != "qie.fx-rate.v1"
            or getattr(fx_rate, "base_currency", None) != "USD"
            or getattr(fx_rate, "quote_currency", None) != "EUR"
            or event_at is None or available_at is None or available_at < event_at
            or available_at > decision_at or decision_at - event_at >= FX_MAX_AGE
            or not _is_hash(getattr(fx_rate, "source_hash", None))):
        raise SizingError("FX rate is not valid at decision time")
    value = _decimal(fx_rate.quote_per_base, "FX rate", Decimal("0"), strict=True)
    if not FX_MIN_EUR_PER_USD <= value <= FX_MAX_EUR_PER_USD:
        raise SizingError("FX rate is outside the plausibility band")
    return value


def size_long(request, risk_policy, fx_rate, fractional_precision=6,
              minimum_notional_usd="1", maximum_quantity=None):
    if not isinstance(request, SizingRequest) or request.schema_version != SIZING_SCHEMA:
        return _empty(request, SizingOutcome.BLOCK, SizingReason.SCHEMA_INVALID)
    if request.mode != RESEARCH_ONLY:
        return _empty(request, SizingOutcome.BLOCK, SizingReason.MODE_NOT_ALLOWED)
    if request.side != "LONG":
        return _empty(request, SizingOutcome.BLOCK, SizingReason.SIDE_NOT_ALLOWED)
    decision_at = _utc(request.decision_at)
    if (decision_at is None or not str(request.request_id).strip()
            or not str(request.symbol).strip() or not str(request.sector).strip()):
        return _empty(request, SizingOutcome.BLOCK, SizingReason.SCHEMA_INVALID)
    try:
        fx = _validate_fx(fx_rate, decision_at)
    except SizingError:
        return _empty(request, SizingOutcome.BLOCK, SizingReason.FX_INVALID)
    try:
        entry = _decimal(request.entry_price_usd, "entry", Decimal("0"), strict=True)
        stop = _decimal(request.stop_price_usd, "stop", Decimal("0"), strict=True)
        minimum_notional = _decimal(
            minimum_notional_usd, "minimum_notional", Decimal("0"), strict=True,
        )
    except SizingError:
        return _empty(
            request, SizingOutcome.BLOCK, SizingReason.SCHEMA_INVALID,
            fx_hash=fx_rate.source_hash,
        )
    if (not isinstance(fractional_precision, int) or isinstance(fractional_precision, bool)
            or not 0 <= fractional_precision <= 9
            or (maximum_quantity is not None and
                (not isinstance(maximum_quantity, int)
                 or isinstance(maximum_quantity, bool) or maximum_quantity < 1))
            or not isinstance(request.existing_symbol_position, bool)):
        return _empty(
            request, SizingOutcome.BLOCK, SizingReason.SCHEMA_INVALID,
            fx_hash=fx_rate.source_hash,
        )
    if fractional_precision == 0:
        maximum_quantity = 1
    if stop >= entry:
        return _empty(
            request, SizingOutcome.BLOCK, SizingReason.STOP_INVALID,
            fx_hash=fx_rate.source_hash,
        )
    state_values = (
        request.current_open_risk_minor,
        request.current_daily_loss_minor,
        request.current_weekly_loss_minor,
        request.current_drawdown_minor,
        request.current_gross_exposure_minor,
        request.current_symbol_exposure_minor,
        request.current_sector_exposure_minor,
        request.open_positions,
    )
    if any(value is None for value in state_values):
        return _empty(
            request, SizingOutcome.BLOCK, SizingReason.UNKNOWN_RISK,
            fx_hash=fx_rate.source_hash,
        )
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in state_values):
        return _empty(
            request, SizingOutcome.BLOCK, SizingReason.SCHEMA_INVALID,
            fx_hash=fx_rate.source_hash,
        )
    if request.current_drawdown_minor >= risk_policy.hard_drawdown_stop_minor:
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.HARD_DRAWDOWN_STOP,
                      fx_hash=fx_rate.source_hash)
    if request.current_drawdown_minor >= risk_policy.drawdown_pause_minor:
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.DRAWDOWN_PAUSE,
                      fx_hash=fx_rate.source_hash)
    if request.current_daily_loss_minor >= risk_policy.max_daily_loss_minor:
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.DAILY_LOSS_LIMIT,
                      fx_hash=fx_rate.source_hash)
    if request.current_weekly_loss_minor >= risk_policy.max_weekly_loss_minor:
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.WEEKLY_LOSS_LIMIT,
                      fx_hash=fx_rate.source_hash)
    if (not request.existing_symbol_position
            and request.open_positions >= risk_policy.max_open_positions):
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.POSITION_COUNT_LIMIT,
                      fx_hash=fx_rate.source_hash)

    risk_budgets = (
        (risk_policy.max_trade_risk_minor, SizingReason.OPEN_RISK_LIMIT),
        (risk_policy.max_open_risk_minor - request.current_open_risk_minor,
         SizingReason.OPEN_RISK_LIMIT),
        (risk_policy.max_daily_loss_minor - request.current_daily_loss_minor
         - request.current_open_risk_minor, SizingReason.DAILY_LOSS_LIMIT),
        (risk_policy.max_weekly_loss_minor - request.current_weekly_loss_minor
         - request.current_open_risk_minor, SizingReason.WEEKLY_LOSS_LIMIT),
        (risk_policy.drawdown_pause_minor - request.current_drawdown_minor
         - request.current_open_risk_minor, SizingReason.DRAWDOWN_PAUSE),
        (risk_policy.hard_drawdown_stop_minor - request.current_drawdown_minor
         - request.current_open_risk_minor, SizingReason.HARD_DRAWDOWN_STOP),
    )
    available_risk, limiting_reason = min(risk_budgets, key=lambda item: item[0])
    if available_risk <= ROUND_TRIP_COST_FLOOR_MINOR:
        return _empty(request, SizingOutcome.NO_TRADE, limiting_reason,
                      fx_hash=fx_rate.source_hash)
    exposure_limits = {
        "GROSS": _minor_limit(risk_policy.capital_minor, risk_policy.max_gross_exposure_bps)
                 - request.current_gross_exposure_minor,
        "SYMBOL": _minor_limit(risk_policy.capital_minor, risk_policy.max_symbol_exposure_bps)
                  - request.current_symbol_exposure_minor,
        "SECTOR": _minor_limit(risk_policy.capital_minor, risk_policy.max_sector_exposure_bps)
                  - request.current_sector_exposure_minor,
    }
    binding_exposure = min(exposure_limits, key=exposure_limits.get)
    available_exposure = exposure_limits[binding_exposure]
    if available_exposure <= 0:
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.EXPOSURE_LIMIT,
                      binding=binding_exposure, fx_hash=fx_rate.source_hash)

    risk_per_share_minor, notional_per_share_minor = _per_share(entry, stop, fx)
    quantity_by_risk = (Decimal(available_risk) - ROUND_TRIP_COST_FLOOR_MINOR) / risk_per_share_minor
    quantity_by_exposure = min(
        Decimal(available_exposure) / notional_per_share_minor,
        MAX_USD_NOTIONAL_PER_SYMBOL / entry,
    )
    binding = "RISK" if quantity_by_risk <= quantity_by_exposure else binding_exposure
    if maximum_quantity is not None and Decimal(maximum_quantity) <= min(
            quantity_by_risk, quantity_by_exposure):
        binding = "QUANTITY"
    precision = Decimal("1").scaleb(-fractional_precision)
    quantity = min(quantity_by_risk, quantity_by_exposure,
                   Decimal(maximum_quantity) if maximum_quantity is not None
                   else quantity_by_risk).quantize(
        precision, rounding=ROUND_DOWN,
    )
    notional_usd = entry * quantity
    if quantity <= 0 or notional_usd < minimum_notional:
        return _empty(request, SizingOutcome.NO_TRADE, SizingReason.BELOW_MINIMUM_NOTIONAL,
                      binding=binding, fx_hash=fx_rate.source_hash)
    actual_risk_minor = int((risk_per_share_minor * quantity
                             + ROUND_TRIP_COST_FLOOR_MINOR).quantize(
                                 Decimal("1"), rounding=ROUND_CEILING))
    if actual_risk_minor > available_risk:
        raise SizingError("rounded quantity exceeded available risk")
    return SizingDecision(
        SizingOutcome.SIZED_RESEARCH, SizingReason.OK, request.request_id,
        request.symbol.strip().upper(), quantity, notional_usd,
        actual_risk_minor, binding, fx_rate.source_hash,
    )


def _per_share(entry, stop, fx):
    stop_risk_per_share_minor = (entry - stop) * fx * Decimal("100")
    gap_buffer_per_share_minor = max(
        stop_risk_per_share_minor * GAP_FRACTION_OF_STOP,
        MIN_GAP_TICKS * USD_TICK * fx * Decimal("100"),
    )
    risk_per_share_minor = stop_risk_per_share_minor + gap_buffer_per_share_minor
    notional_per_share_minor = entry * fx * Decimal("100")
    return risk_per_share_minor, notional_per_share_minor


def within_symbol_budget(entry, fx):
    rate = _decimal(fx, "EUR per USD", Decimal(0), strict=True)
    return (FX_MIN_EUR_PER_USD <= rate <= FX_MAX_EUR_PER_USD
            and 0 < entry * rate * 100 <= policy.SYMBOL_MINOR)


def paper_amounts(entry, stop, fx):
    rate = _decimal(fx, "EUR per USD", Decimal(0), strict=True)
    if not FX_MIN_EUR_PER_USD <= rate <= FX_MAX_EUR_PER_USD or not 0 < stop < entry:
        raise SizingError("invalid paper FX or stop")
    risk, notional = _per_share(entry, stop, rate)
    return (int((risk + ROUND_TRIP_COST_FLOOR_MINOR).to_integral_value(rounding=ROUND_CEILING)),
            int(notional.to_integral_value(rounding=ROUND_HALF_UP)))
