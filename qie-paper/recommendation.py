#!/usr/bin/env python3
"""Traceable recommendation card and paper release gate for QIE."""

import datetime
import importlib.util
from pathlib import Path
import hashlib
import json
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


def _load_sizing():
    path = Path(__file__).resolve().parents[1] / "qie-research" / "sizing.py"
    spec = importlib.util.spec_from_file_location("qie_release_sizing", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_sizing = _load_sizing()


CARD_SCHEMA = "qie.recommendation-card.v1"
RELEASE_SCHEMA = "qie.recommendation-release.v1"


class RecommendationError(ValueError):
    pass


class RecommendationStatus(str, Enum):
    NO_TRADE = "NO_TRADE"
    PREVIEW_ONLY = "PREVIEW_ONLY"
    READY_FOR_OWNER_PAPER_APPROVAL = "READY_FOR_OWNER_PAPER_APPROVAL"


class RecommendationInput(NamedTuple):
    recommendation_id: str
    strategy_id: str
    symbol: str
    side: str
    decision_at: datetime.datetime
    expires_at: datetime.datetime
    entry_price: str
    stop_price: str
    target_price: str
    quantity: str
    risk_minor: int
    notional_minor: int
    signal_status: str
    signal_hash: str
    certification_outcome: str
    certification_hash: str
    effective_trades: int
    ci_lower_net_r: str
    profit_factor: str
    maximum_drawdown_r: str
    cost_stress_passed: bool
    regime: str
    regime_hash: str
    market_snapshot_hash: str
    feature_vector_hash: str
    risk_verdict: str
    risk_decision_hash: str
    sizing_hash: str
    reservation_id: str
    data_fresh: bool
    session_open: bool
    paper_program_authorized: bool
    paper_authorization_hash: object
    eur_per_usd: str
    fx_source_hash: str


class RecommendationCard(NamedTuple):
    schema_version: str
    recommendation_id: str
    strategy_id: str
    symbol: str
    side: str
    decision_at: datetime.datetime
    expires_at: datetime.datetime
    entry_price: str
    stop_price: str
    target_price: str
    quantity: str
    risk_minor: int
    notional_minor: int
    status: RecommendationStatus
    reasons: tuple
    effective_trades: int
    ci_lower_net_r: str
    profit_factor: str
    maximum_drawdown_r: str
    regime: str
    signal_hash: str
    certification_hash: str
    regime_hash: str
    market_snapshot_hash: str
    feature_vector_hash: str
    risk_decision_hash: str
    sizing_hash: str
    paper_authorization_hash: object
    reservation_id: str
    eur_per_usd: str
    fx_source_hash: str
    card_hash: str


class RecommendationRelease(NamedTuple):
    schema_version: str
    recommendation_id: str
    recommendation_hash: str
    strategy_id: str
    symbol: str
    side: str
    decision_at: datetime.datetime
    expires_at: datetime.datetime
    entry_price: str
    stop_price: str
    target_price: str
    quantity: str
    risk_minor: int
    notional_minor: int
    certification_hash: str
    risk_decision_hash: str
    reservation_id: str
    status: str
    eur_per_usd: str
    fx_source_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise RecommendationError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise RecommendationError("%s is not finite" % name)
    return result


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _hash(value):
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
    return hashlib.sha256(json.dumps(
        convert(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def build_card(item, now, *, preview_only=False):
    if not isinstance(item, RecommendationInput):
        raise RecommendationError("recommendation input is invalid")
    now, decision, expires = map(_utc, (now, item.decision_at, item.expires_at))
    if (None in (now, decision, expires) or not decision <= now < expires
            or not str(item.recommendation_id).strip()
            or not str(item.strategy_id).strip() or not str(item.symbol).strip()
            or item.side != "LONG"):
        raise RecommendationError("recommendation identity or TTL is invalid")
    hashes = (
        item.signal_hash, item.certification_hash, item.regime_hash,
        item.market_snapshot_hash, item.feature_vector_hash,
        item.risk_decision_hash, item.sizing_hash, item.fx_source_hash,
    )
    if not all(_is_hash(value) for value in hashes) or not str(item.reservation_id).strip():
        raise RecommendationError("recommendation provenance is incomplete")
    entry, stop, target, quantity = map(
        _decimal, (item.entry_price, item.stop_price, item.target_price, item.quantity),
        ("entry", "stop", "target", "quantity"),
    )
    if not stop < entry < target or quantity <= 0:
        raise RecommendationError("recommendation price geometry is invalid")
    if (not isinstance(item.effective_trades, int)
            or isinstance(item.effective_trades, bool) or item.effective_trades < 0
            or not isinstance(item.risk_minor, int) or isinstance(item.risk_minor, bool)
            or not isinstance(item.notional_minor, int) or isinstance(item.notional_minor, bool)
            or not all(isinstance(value, bool) for value in (
                item.cost_stress_passed, item.data_fresh, item.session_open,
                item.paper_program_authorized))):
        raise RecommendationError("recommendation metric types are invalid")
    for value, name in (
            (item.ci_lower_net_r, "CI lower"), (item.profit_factor, "profit factor"),
            (item.maximum_drawdown_r, "drawdown")):
        _decimal(value, name)
    reasons = []
    try:
        amounts = _sizing.paper_amounts(entry, stop, item.eur_per_usd)
    except _sizing.SizingError as exc:
        raise RecommendationError("paper amount evidence invalid") from exc
    gates = (
        (amounts ==
         (item.risk_minor, item.notional_minor), "AMOUNT_MISMATCH"),
        (entry <= _sizing.MAX_USD_NOTIONAL_PER_SYMBOL, "USD_LIMIT_EXCEEDED"),
        (item.signal_status == "CANDIDATE", "SIGNAL_NOT_CANDIDATE"),
        (item.certification_outcome == "QUANT_GATE_PASS", "STRATEGY_NOT_CERTIFIED"),
        (item.effective_trades >= 300, "EFFECTIVE_SAMPLE_TOO_SMALL"),
        (_decimal(item.ci_lower_net_r, "CI lower") > 0, "CI_NOT_POSITIVE"),
        (_decimal(item.profit_factor, "profit factor") >= Decimal("1.3"), "PROFIT_FACTOR_TOO_LOW"),
        (_decimal(item.maximum_drawdown_r, "drawdown") <= Decimal("10"), "DRAWDOWN_TOO_HIGH"),
        (item.cost_stress_passed, "COST_STRESS_FAILED"),
        (item.risk_verdict == "PASS_RESEARCH", "RISK_GATE_NOT_PASSED"),
        (item.data_fresh, "DATA_STALE"),
        (item.session_open, "SESSION_CLOSED"),
        (preview_only is True or item.paper_program_authorized, "PAPER_PROGRAM_NOT_AUTHORIZED"),
        ((not item.paper_program_authorized) or _is_hash(item.paper_authorization_hash),
         "PAPER_AUTHORIZATION_PROVENANCE_INVALID"),
        (item.risk_minor > 0 and item.risk_minor <= 100, "RISK_LIMIT_EXCEEDED"),
        (0 < item.notional_minor <= _sizing.policy.SYMBOL_MINOR
         and _sizing.within_symbol_budget(entry, item.eur_per_usd), "SYMBOL_LIMIT_EXCEEDED"),
        (quantity == quantity.to_integral_value(), "WHOLE_SHARE_REQUIRED"),
        (quantity == 1, "ONE_SHARE_LIMIT"),
    )
    reasons.extend(reason for passed, reason in gates if not passed)
    status = (RecommendationStatus.READY_FOR_OWNER_PAPER_APPROVAL
              if not reasons else RecommendationStatus.NO_TRADE)
    if preview_only is True and not reasons:
        status = RecommendationStatus.PREVIEW_ONLY
    projection = {
        "schema_version": CARD_SCHEMA,
        "recommendation_id": item.recommendation_id,
        "strategy_id": item.strategy_id,
        "symbol": item.symbol.strip().upper(),
        "side": item.side,
        "decision_at": decision,
        "expires_at": expires,
        "entry_price": format(entry, "f"),
        "stop_price": format(stop, "f"),
        "target_price": format(target, "f"),
        "quantity": format(quantity, "f"),
        "risk_minor": item.risk_minor,
        "notional_minor": item.notional_minor,
        "status": status,
        "reasons": tuple(reasons) if reasons else ("ALL_PRE_PAPER_GATES_PASSED",),
        "effective_trades": item.effective_trades,
        "ci_lower_net_r": str(item.ci_lower_net_r),
        "profit_factor": str(item.profit_factor),
        "maximum_drawdown_r": str(item.maximum_drawdown_r),
        "regime": str(item.regime),
        "signal_hash": item.signal_hash,
        "certification_hash": item.certification_hash,
        "regime_hash": item.regime_hash,
        "market_snapshot_hash": item.market_snapshot_hash,
        "feature_vector_hash": item.feature_vector_hash,
        "risk_decision_hash": item.risk_decision_hash,
        "sizing_hash": item.sizing_hash,
        "paper_authorization_hash": item.paper_authorization_hash,
        "reservation_id": item.reservation_id,
        "eur_per_usd": item.eur_per_usd, "fx_source_hash": item.fx_source_hash,
    }
    return RecommendationCard(*projection.values(), _hash(projection))


def validate_card(card):
    if not isinstance(card, RecommendationCard) or card.schema_version != CARD_SCHEMA:
        raise RecommendationError("unsupported recommendation card")
    projection = {field: getattr(card, field) for field in card._fields[:-1]}
    if card.card_hash != _hash(projection):
        raise RecommendationError("recommendation card hash mismatch")
    return True


def release_for_paper(card, *, preview_only=False):
    validate_card(card)
    required = (RecommendationStatus.PREVIEW_ONLY if preview_only is True
                else RecommendationStatus.READY_FOR_OWNER_PAPER_APPROVAL)
    if card.status != required:
        raise RecommendationError("NO_TRADE card cannot be released")
    return RecommendationRelease(
        RELEASE_SCHEMA, card.recommendation_id, card.card_hash,
        card.strategy_id, card.symbol, card.side, card.decision_at,
        card.expires_at, card.entry_price, card.stop_price, card.target_price,
        card.quantity, card.risk_minor, card.notional_minor,
        card.certification_hash, card.risk_decision_hash,
        card.reservation_id, card.status.value, card.eur_per_usd, card.fx_source_hash,
    )
