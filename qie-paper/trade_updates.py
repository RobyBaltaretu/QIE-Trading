#!/usr/bin/env python3
"""Strict Alpaca paper trade-update parsing and OMS projection."""

import datetime
import json
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class TradeUpdateError(ValueError):
    pass


class TradeUpdate(NamedTuple):
    event: str
    client_order_id: str
    broker_order_id: str
    broker_status: str
    execution_id: object
    quantity: object
    price: object
    occurred_at: datetime.datetime


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(datetime.timezone.utc)


def _positive(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise TradeUpdateError("trade update numeric field is invalid") from exc
    if not result.is_finite() or result <= 0:
        raise TradeUpdateError("trade update numeric field is invalid")
    return format(result, "f")


def parse(raw):
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise TradeUpdateError("trade update is not UTF-8 JSON") from exc
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise TradeUpdateError("trade update is not JSON") from exc
    if not isinstance(raw, dict) or raw.get("stream") != "trade_updates":
        raise TradeUpdateError("unexpected Alpaca stream message")
    data = raw.get("data")
    order = data.get("order") if isinstance(data, dict) else None
    event = data.get("event") if isinstance(data, dict) else None
    allowed = {"new", "accepted", "pending_new", "partial_fill", "fill",
               "canceled", "expired", "rejected"}
    occurred_at = _timestamp(data.get("timestamp") or order.get("updated_at")) \
        if isinstance(order, dict) else None
    if (event not in allowed or occurred_at is None
            or not isinstance(order.get("client_order_id"), str)
            or not order["client_order_id"].startswith("qie-")
            or not str(order.get("id", "")).strip()
            or not str(order.get("status", "")).strip()):
        raise TradeUpdateError("trade update identity is invalid")
    execution_id = quantity = price = None
    if event in {"partial_fill", "fill"}:
        execution_id = data.get("execution_id")
        if not str(execution_id or "").strip():
            raise TradeUpdateError("fill execution ID is missing")
        quantity, price = _positive(data.get("qty")), _positive(data.get("price"))
    return TradeUpdate(
        event, order["client_order_id"], str(order["id"]),
        str(order["status"]), execution_id, quantity, price, occurred_at,
    )


def apply(connection, update, oms_module):
    if not isinstance(update, TradeUpdate):
        raise TradeUpdateError("parsed trade update is required")
    state = oms_module.find_by_client_order_id(connection, update.client_order_id)
    if update.broker_order_id != state.broker_order_id and state.broker_order_id is not None:
        raise TradeUpdateError("broker order ID changed for OMS intent")
    oms_module.reconcile(
        connection, state.intent.intent_id, update.broker_order_id,
        update.broker_status, update.occurred_at,
    )
    if update.event in {"partial_fill", "fill"}:
        oms_module.record_fill(
            connection, state.intent.intent_id, update.execution_id,
            update.quantity, update.price, update.occurred_at,
        )
    return oms_module.get_state(connection, state.intent.intent_id)
