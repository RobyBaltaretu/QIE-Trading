#!/usr/bin/env python3
"""Validate Alpaca nested bracket responses before binding exit legs to OMS."""

import datetime
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class BracketReconciliationError(ValueError):
    pass


class BracketSnapshot(NamedTuple):
    client_order_id: str
    broker_order_id: str
    group_id: str
    symbol: str
    legs: tuple


def _decimal(value, name, allow_zero=False):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise BracketReconciliationError("%s is invalid" % name) from exc
    if not result.is_finite() or result < 0 or (result == 0 and not allow_zero):
        raise BracketReconciliationError("%s is invalid" % name)
    return format(result, "f")


def parse(payload):
    if not isinstance(payload, dict):
        raise BracketReconciliationError("nested bracket response is not an object")
    client_order_id = payload.get("client_order_id")
    broker_order_id = payload.get("id")
    group_id = payload.get("group_id")
    symbol = str(payload.get("symbol", "")).strip().upper()
    if (not isinstance(client_order_id, str) or not client_order_id.startswith("qie-")
            or not str(broker_order_id or "").strip()
            or not isinstance(group_id, str) or not group_id.strip()
            or payload.get("group_role") != "entry"
            or payload.get("order_class") != "bracket"
            or payload.get("side") != "buy" or not symbol):
        raise BracketReconciliationError("nested bracket entry identity is invalid")
    raw_legs = payload.get("legs")
    if not isinstance(raw_legs, list) or len(raw_legs) != 2:
        raise BracketReconciliationError("nested bracket must contain two exit legs")
    legs = []
    roles = set()
    for item in raw_legs:
        if not isinstance(item, dict):
            raise BracketReconciliationError("nested bracket leg is invalid")
        role = item.get("group_role")
        if (role not in {"take_profit", "stop_loss"} or role in roles
                or item.get("group_id") != group_id
                or str(item.get("symbol", "")).strip().upper() != symbol
                or item.get("side") != "sell"):
            raise BracketReconciliationError("nested bracket leg relationship is invalid")
        roles.add(role)
        order_id = str(item.get("id", "")).strip()
        leg_client_id = str(item.get("client_order_id", "")).strip()
        status = str(item.get("status", "")).strip()
        if not order_id or not leg_client_id or not status:
            raise BracketReconciliationError("nested bracket leg identity is incomplete")
        quantity = _decimal(item.get("qty"), "bracket leg quantity")
        filled = _decimal(item.get("filled_qty", "0"), "bracket leg filled quantity", True)
        average = item.get("filled_avg_price")
        if Decimal(filled) > 0:
            average = _decimal(average, "bracket leg average fill price")
        elif average not in {None, "", "0", "0.0"}:
            raise BracketReconciliationError("unfilled bracket leg has an average fill price")
        else:
            average = None
        legs.append({
            "role": role, "broker_order_id": order_id,
            "client_order_id": leg_client_id, "broker_status": status,
            "quantity": quantity, "filled_quantity": filled,
            "average_fill_price": average,
            "limit_price": item.get("limit_price"),
            "stop_price": item.get("stop_price"),
        })
    return BracketSnapshot(
        client_order_id, str(broker_order_id), group_id, symbol,
        tuple(sorted(legs, key=lambda item: item["role"])),
    )


def apply(connection, snapshot, oms_module, recorded_at):
    if not isinstance(snapshot, BracketSnapshot):
        raise BracketReconciliationError("parsed bracket snapshot is required")
    state = oms_module.find_by_client_order_id(connection, snapshot.client_order_id)
    if (snapshot.broker_order_id != state.broker_order_id
            or snapshot.symbol != state.intent.symbol):
        raise BracketReconciliationError("nested bracket does not match OMS entry")
    by_role = {item["role"]: item for item in snapshot.legs}
    take_profit = by_role["take_profit"]
    stop_loss = by_role["stop_loss"]
    try:
        target = Decimal(str(take_profit["limit_price"]))
        stop = Decimal(str(stop_loss["stop_price"]))
    except (InvalidOperation, TypeError) as exc:
        raise BracketReconciliationError("nested bracket exit prices are invalid") from exc
    if (target != Decimal(state.intent.target_price)
            or stop != Decimal(state.intent.stop_price)):
        raise BracketReconciliationError("nested bracket exit prices differ from intent")
    oms_module.sync_bracket(
        connection, state.intent.intent_id, snapshot.broker_order_id,
        snapshot.group_id, list(snapshot.legs), recorded_at,
    )
    return oms_module.get_state(connection, state.intent.intent_id)
