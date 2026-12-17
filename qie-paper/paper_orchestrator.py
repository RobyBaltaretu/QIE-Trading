#!/usr/bin/env python3
"""Fail-closed composition from certified recommendation to paper OMS."""

import datetime
import hashlib
import json
import secrets
from decimal import Decimal, ROUND_HALF_UP
from typing import NamedTuple


class PaperOrchestratorError(RuntimeError):
    pass


class Proposal(NamedTuple):
    recommendation_id: str
    strategy_id: str
    symbol: str
    sector: str
    decision_at: datetime.datetime
    expires_at: datetime.datetime
    entry_price: str
    stop_price: str
    target_price: str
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


class PreparedRecommendation(NamedTuple):
    sizing_decision: object
    risk_decision_hash: str
    sizing_hash: str
    card: object
    release: object


class DryRunResult(NamedTuple):
    prepared: PreparedRecommendation
    preflight_report: object
    permit: object
    preview: object
    oms_preview_state: object
    get_calls: int
    post_calls: int


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, Decimal):
        return format(value, "f")
    return value


def _hash(value):
    return hashlib.sha256(json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()


def prepare(proposal, sizing_request, risk_policy, fx_rate, reservation_connection,
            modules, now, gateway_snapshot=None):
    if (not isinstance(proposal, Proposal)
            or sizing_request.request_id != proposal.recommendation_id
            or sizing_request.symbol.strip().upper() != proposal.symbol.strip().upper()
            or sizing_request.sector != proposal.sector
            or sizing_request.decision_at != proposal.decision_at
            or sizing_request.entry_price_usd != proposal.entry_price
            or sizing_request.stop_price_usd != proposal.stop_price):
        raise PaperOrchestratorError("proposal and sizing request do not match")
    gateway = modules.get("risk_gateway")
    if gateway is None or not isinstance(gateway_snapshot, gateway.RiskSnapshot):
        raise PaperOrchestratorError("a risk gateway snapshot is required")
    if (gateway_snapshot.now != now or gateway_snapshot.mode != gateway.RESEARCH_ONLY
            or gateway_snapshot.symbol.strip().upper() != proposal.symbol.strip().upper()
            or gateway_snapshot.side != "LONG"
            or Decimal(str(gateway_snapshot.entry)) != Decimal(proposal.entry_price)
            or Decimal(str(gateway_snapshot.stop)) != Decimal(proposal.stop_price)
            or Decimal(str(gateway_snapshot.target)) != Decimal(proposal.target_price)):
        raise PaperOrchestratorError("risk gateway snapshot does not match the proposal")
    gateway_decision = gateway.evaluate(gateway_snapshot)
    if gateway_decision.verdict != gateway.Verdict.PASS_RESEARCH:
        raise PaperOrchestratorError(
            "risk gateway blocked preparation: %s" % ",".join(
                reason.value for reason in gateway_decision.reason_codes))
    decision = modules["sizing"].size_long(
        sizing_request, risk_policy, fx_rate, fractional_precision=0,
        minimum_notional_usd="1", maximum_quantity=1,
    )
    if getattr(decision.outcome, "value", decision.outcome) != "SIZED_RESEARCH":
        raise PaperOrchestratorError(
            "sizing blocked paper preparation: %s" % getattr(decision.reason, "value", decision.reason)
        )
    sizing_hash = _hash(decision)
    risk_decision_hash = _hash({
        "gateway_decision": gateway_decision,
        "sizing_request": sizing_request, "sizing_decision": decision,
        "risk_policy": risk_policy, "fx_source_hash": fx_rate.source_hash,
    })
    reservation_id = modules["reservations"].derive_reservation_id(
        proposal.recommendation_id, risk_decision_hash,
    )
    notional_minor = int((
        decision.notional_usd * Decimal(str(fx_rate.quote_per_base)) * Decimal("100")
    ).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    item = modules["recommendation"].RecommendationInput(
        proposal.recommendation_id, proposal.strategy_id, proposal.symbol, "LONG",
        proposal.decision_at, proposal.expires_at, proposal.entry_price,
        proposal.stop_price, proposal.target_price, format(decision.quantity, "f"),
        decision.risk_minor, notional_minor, proposal.signal_status,
        proposal.signal_hash, proposal.certification_outcome,
        proposal.certification_hash, proposal.effective_trades,
        proposal.ci_lower_net_r, proposal.profit_factor,
        proposal.maximum_drawdown_r, proposal.cost_stress_passed,
        proposal.regime, proposal.regime_hash, proposal.market_snapshot_hash,
        proposal.feature_vector_hash, gateway_decision.verdict.value, risk_decision_hash,
        sizing_hash, reservation_id, now < gateway_decision.expires_at,
        gateway_snapshot.session_open, False, None, str(fx_rate.quote_per_base), fx_rate.source_hash,
    )
    card = modules["recommendation"].build_card(item, now, preview_only=True)
    release = modules["recommendation"].release_for_paper(card, preview_only=True)
    modules["reservations"].reserve(
        reservation_connection, reservation_id, card.card_hash,
        risk_decision_hash, decision.risk_minor, notional_minor,
        now, proposal.expires_at, release=release,
    )
    return PreparedRecommendation(decision, risk_decision_hash, sizing_hash, card, release)


def dry_run(prepared, credentials, execution_config, data_health, local_positions,
            unresolved_submission_count, kill_switch, owner_reply,
            reservation_connection, risk_validator, sender, now, modules, clock=None):
    methods = []

    def get_only_sender(method, url, headers, body, timeout_seconds):
        methods.append(method)
        if method != "GET" or body is not None:
            raise PaperOrchestratorError("dry-run blocked a non-GET network request")
        return sender(method, url, headers, body, timeout_seconds)

    preview_key = secrets.token_bytes(32)
    report = modules["broker_preflight"].collect(
        prepared.release, credentials, execution_config, data_health,
        tuple(local_positions), unresolved_submission_count, kill_switch, now,
        get_only_sender, modules["alpaca_client"], modules["snapshots"],
        modules["preflight"],
        preview_only=True, clock=clock, signing_key=preview_key,
    )
    now = report.evaluated_at
    # Preview-only key is ephemeral: no POST and no durable authorization.
    permit = modules["oms"].create_owner_permit(
        prepared.release, owner_reply, now, preview_key,
    )
    preview = modules["execution"].preview_submission(
        prepared.release, permit, report, execution_config,
        modules["oms"], modules["alpaca_client"], modules["preflight"],
        lambda release, intent, at: modules["reservations"].validate_active(
            reservation_connection, release, intent, at,
        ), risk_validator, now, preview_key,
    )
    simulation = modules["oms"].connect(":memory:")
    try:
        modules["oms"].register_intent(simulation, preview.intent, now)
        simulated_state = modules["oms"].get_state(simulation, preview.intent.intent_id)
    finally:
        simulation.close()
    return DryRunResult(prepared, report, permit, preview, simulated_state.status.value,
                        methods.count("GET"), methods.count("POST"))


def execute(prepared, permit, preflight_report, execution_config, credentials,
            reservation_connection, oms_connection, risk_validator, sender,
            now, modules):
    if prepared.release.status != "READY_FOR_OWNER_PAPER_APPROVAL":
        raise PaperOrchestratorError("research preview cannot execute")
    permit_key = modules["owner_permit_secret"].load(
        modules["owner_permit_secret"].default_path(), modules["secret_store"],
    )
    return modules["execution"].submit_once(
        prepared.release, permit, preflight_report, execution_config, credentials,
        modules["oms"], modules["alpaca_client"], modules["preflight"],
        lambda release, intent, at: modules["reservations"].validate_and_bind(
            reservation_connection, release, intent, at, permit,
        ), risk_validator, oms_connection, sender, now, permit_key,
    )
