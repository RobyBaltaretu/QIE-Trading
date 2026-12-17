#!/usr/bin/env python3
"""Transactional composition of QIE preflight, OMS and Alpaca paper client."""

import hashlib
import json
from typing import NamedTuple


class ExecutionError(RuntimeError):
    pass


class SubmissionPreview(NamedTuple):
    intent: object
    method: str
    url: str
    payload: dict
    payload_hash: str
    network_calls: int
    post_calls: int


def preview_submission(release, permit, preflight_report, config,
                       oms_module, client_module, preflight_module,
                       reservation_validator, risk_validator, now, permit_key):
    """Validate the executable path and materialize the POST without sending it."""
    try:
        preflight_module.validate_report(preflight_report, release, permit_key)
    except Exception as exc:
        raise ExecutionError("paper preflight integrity validation failed") from exc
    if (getattr(preflight_report.status, "value", preflight_report.status) != "READY"
            or preflight_report.recommendation_hash != release.recommendation_hash):
        raise ExecutionError("paper preflight is not ready for this recommendation")
    intent = oms_module.build_intent(release, permit, now, permit_key,
                                     preview_only=preflight_report.preview_only)
    if not callable(risk_validator) or risk_validator(now) is not True:
        raise ExecutionError("paper loss ledger or kill switch blocks preview")
    if (not callable(reservation_validator)
            or reservation_validator(release, intent, now) is not True):
        raise ExecutionError("durable paper risk reservation is not active")
    request = client_module.order_submit_request(oms_module.alpaca_bracket_payload(intent))
    payload = request.body
    payload_hash = hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()
    return SubmissionPreview(
        intent, request.method, client_module.request_url(config, request),
        payload, payload_hash, 0, 0,
    )


def submit_once(release, permit, preflight_report, config, credentials,
                oms_module, client_module, preflight_module, reservation_validator,
                risk_validator, connection, sender, now, permit_key):
    try:
        preflight_module.validate_report(preflight_report, release, permit_key)
    except Exception as exc:
        raise ExecutionError("paper preflight integrity validation failed") from exc
    if (getattr(preflight_report, "status", None) != "READY"
            and getattr(getattr(preflight_report, "status", None), "value", None) != "READY"):
        raise ExecutionError("paper preflight is not ready")
    if (preflight_report.preview_only or
            not 0 <= (now - preflight_report.evaluated_at).total_seconds() <= 10):
        raise ExecutionError("submission requires a fresh execution preflight")
    if (config.mode != "PAPER" or not config.network_enabled
            or not config.owner_paper_authorized or not config.live_trading_forbidden
            or config.trading_base_url != "https://paper-api.alpaca.markets"):
        raise ExecutionError("paper execution config is not enabled")
    if preflight_report.recommendation_hash != release.recommendation_hash:
        raise ExecutionError("preflight does not match recommendation")
    intent = oms_module.build_intent(release, permit, now, permit_key)
    if not callable(risk_validator) or risk_validator(now) is not True:
        raise ExecutionError("paper loss ledger or kill switch blocks execution")
    if not callable(reservation_validator) or reservation_validator(release, intent, now) is not True:
        raise ExecutionError("durable paper risk reservation is not active")
    oms_module.register_intent(connection, intent, now)
    oms_module.mark_submit_started(connection, intent.intent_id, now)
    request = client_module.order_submit_request(oms_module.alpaca_bracket_payload(intent))
    try:
        response = client_module.execute(config, credentials, request, sender)
    except client_module.AmbiguousSubmitError as exc:
        oms_module.mark_submission_unknown(
            connection, intent.intent_id, now, exc.__class__.__name__,
        )
        return oms_module.get_state(connection, intent.intent_id)
    except client_module.DefinitiveRejectError as exc:
        oms_module.mark_definitive_reject(
            connection, intent.intent_id, now, exc.error_code,
        )
        return oms_module.get_state(connection, intent.intent_id)
    payload = response.payload
    if (not isinstance(payload, dict) or payload.get("client_order_id") != intent.client_order_id
            or not payload.get("id") or not payload.get("status")):
        oms_module.mark_submission_unknown(
            connection, intent.intent_id, now, "INVALID_ACK_RESPONSE",
        )
        return oms_module.get_state(connection, intent.intent_id)
    oms_module.acknowledge(
        connection, intent.intent_id, payload["id"], payload["status"], now,
    )
    return oms_module.get_state(connection, intent.intent_id)


def reconcile_unknown(intent_id, config, credentials, oms_module, client_module,
                      connection, sender, now):
    state = oms_module.get_state(connection, intent_id)
    if state.status.value not in {"SUBMITTING", "SUBMISSION_UNKNOWN"}:
        raise ExecutionError("OMS intent is not awaiting reconciliation")
    request = client_module.order_by_client_id_request(state.intent.client_order_id)
    response = client_module.execute(config, credentials, request, sender)
    payload = response.payload
    if (not isinstance(payload, dict) or payload.get("client_order_id") != state.intent.client_order_id
            or not payload.get("id") or not payload.get("status")):
        raise ExecutionError("broker reconciliation response is invalid")
    oms_module.reconcile(
        connection, intent_id, payload["id"], payload["status"], now,
    )
    return oms_module.get_state(connection, intent_id)


def reconcile_bracket(intent_id, config, credentials, oms_module, client_module,
                      bracket_module, connection, sender, now):
    state = oms_module.get_state(connection, intent_id)
    if state.broker_order_id is None:
        raise ExecutionError("OMS intent has no acknowledged broker order")
    request = client_module.order_by_id_request(state.broker_order_id)
    response = client_module.execute(config, credentials, request, sender)
    try:
        payload = response.payload
        if (not isinstance(payload, dict) or payload.get("id") != state.broker_order_id
                or payload.get("client_order_id") != state.intent.client_order_id
                or not payload.get("status")):
            raise ExecutionError("nested order response does not match OMS entry")
        oms_module.reconcile(
            connection, intent_id, payload["id"], payload["status"], now,
            payload.get("filled_qty"), payload.get("filled_avg_price"),
        )
        snapshot = bracket_module.parse(response.payload)
        return bracket_module.apply(connection, snapshot, oms_module, now)
    except Exception as exc:
        raise ExecutionError("Alpaca bracket reconciliation failed closed") from exc


def cancel_unfilled_entry(intent_id, config, credentials, oms_module,
                          client_module, connection, sender, now):
    state = oms_module.get_state(connection, intent_id)
    if (state.broker_order_id is None or state.status.value != "ACKNOWLEDGED"
            or state.filled_quantity != "0"):
        raise ExecutionError("only an acknowledged, unfilled QIE entry may be canceled")
    oms_module.mark_cancel_requested(connection, intent_id, now)
    response = client_module.execute(
        config, credentials,
        client_module.cancel_order_request(state.broker_order_id), sender,
    )
    if response.status_code not in {200, 202, 204}:
        raise ExecutionError("paper cancellation was not acknowledged")
    # Alpaca's DELETE acknowledgement only starts cancellation. A fill can
    # still arrive before the broker confirms a terminal state.
    return oms_module.get_state(connection, intent_id)


def confirm_entry_cancel(intent_id, config, credentials, oms_module,
                         client_module, connection, sender, now):
    state = oms_module.get_state(connection, intent_id)
    if state.status.value not in {"PENDING_CANCEL", "CANCELED"} or state.broker_order_id is None:
        raise ExecutionError("entry cancellation is not pending")
    response = client_module.execute(
        config, credentials,
        client_module.order_by_id_request(state.broker_order_id), sender,
    )
    payload = response.payload
    if (not isinstance(payload, dict) or payload.get("id") != state.broker_order_id
            or payload.get("client_order_id") != state.intent.client_order_id):
        raise ExecutionError("cancel confirmation does not match QIE entry")
    broker_status = payload.get("status")
    if broker_status in {"new", "accepted", "pending_new", "pending_cancel"}:
        if state.status.value == "CANCELED" or payload.get("filled_qty", "0") != "0":
            raise ExecutionError("inconsistent cancellation evidence")
        return state
    if broker_status not in {"pending_cancel", "canceled", "expired",
                             "partially_filled", "filled", "rejected"}:
        raise ExecutionError("cancel confirmation has an unsupported status")
    if payload.get("filled_qty") is None:
        raise ExecutionError("cancel confirmation lacks cumulative quantity")
    oms_module.reconcile(connection, intent_id, state.broker_order_id,
                         broker_status, now, payload["filled_qty"], payload.get("filled_avg_price"))
    return oms_module.get_state(connection, intent_id)
