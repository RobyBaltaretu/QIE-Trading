#!/usr/bin/env python3
"""Strict parsing of Alpaca paper account, asset, clock and inventory snapshots."""

import datetime
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class SnapshotError(ValueError):
    pass


class AccountSnapshot(NamedTuple):
    endpoint_host: str
    account_status: str
    trading_blocked: bool
    account_blocked: bool
    trade_suspended_by_user: bool
    buying_power_usd: str
    captured_at: datetime.datetime
    source_hash: str


class AssetSnapshot(NamedTuple):
    symbol: str
    active: bool
    tradable: bool
    fractionable: bool
    asset_class: str
    captured_at: datetime.datetime
    source_hash: str


class ClockSnapshot(NamedTuple):
    is_open: bool
    captured_at: datetime.datetime
    next_close: datetime.datetime
    source_hash: str


class InventorySnapshot(NamedTuple):
    open_order_count: int
    broker_position_count: int
    positions_match: bool
    broker_positions: tuple


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        return _utc(datetime.datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise SnapshotError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise SnapshotError("%s is not finite" % name)
    return result


def parse_account(payload, captured_at, source_hash):
    captured_at = _utc(captured_at)
    if (not isinstance(payload, dict) or captured_at is None or not _is_hash(source_hash)
            or not all(isinstance(payload.get(key), bool) for key in (
                "trading_blocked", "account_blocked", "trade_suspended_by_user"))
            or not str(payload.get("status", "")).strip()):
        raise SnapshotError("Alpaca account response is invalid")
    buying_power = _decimal(payload.get("buying_power"), "buying power")
    if buying_power < 0:
        raise SnapshotError("buying power is negative")
    return AccountSnapshot(
        "paper-api.alpaca.markets", str(payload["status"]),
        payload["trading_blocked"], payload["account_blocked"],
        payload["trade_suspended_by_user"], format(buying_power, "f"),
        captured_at, source_hash,
    )


def parse_asset(payload, captured_at, source_hash):
    captured_at = _utc(captured_at)
    if (not isinstance(payload, dict) or captured_at is None or not _is_hash(source_hash)
            or not str(payload.get("symbol", "")).strip()
            or not all(isinstance(payload.get(key), bool) for key in (
                "tradable", "fractionable"))):
        raise SnapshotError("Alpaca asset response is invalid")
    return AssetSnapshot(
        str(payload["symbol"]).upper(), payload.get("status") == "active",
        payload["tradable"], payload["fractionable"],
        str(payload.get("class", "")), captured_at, source_hash,
    )


def parse_clock(payload, captured_at, source_hash):
    captured_at = _utc(captured_at)
    next_close = _timestamp(payload.get("next_close")) if isinstance(payload, dict) else None
    broker_time = _timestamp(payload.get("timestamp")) if isinstance(payload, dict) else None
    if (not isinstance(payload, dict) or captured_at is None or next_close is None
            or broker_time is None
            or not _is_hash(source_hash) or not isinstance(payload.get("is_open"), bool)):
        raise SnapshotError("Alpaca clock response is invalid")
    if abs((captured_at - broker_time).total_seconds()) > 5:
        raise SnapshotError("local clock differs from Alpaca by more than five seconds")
    return ClockSnapshot(payload["is_open"], captured_at, next_close, source_hash)


def parse_inventory(orders_payload, positions_payload, local_positions):
    if not isinstance(orders_payload, list) or not isinstance(positions_payload, list):
        raise SnapshotError("Alpaca inventory response is invalid")
    broker = {}
    for position in positions_payload:
        if not isinstance(position, dict) or not str(position.get("symbol", "")).strip():
            raise SnapshotError("Alpaca position is invalid")
        symbol = str(position["symbol"]).upper()
        quantity = _decimal(position.get("qty"), "position quantity")
        if quantity < 0 or symbol in broker:
            raise SnapshotError("Alpaca position quantity or duplicate is invalid")
        broker[symbol] = quantity
    local = {}
    for symbol, quantity in local_positions:
        symbol = str(symbol).upper()
        quantity = _decimal(quantity, "local position quantity")
        if quantity < 0 or symbol in local:
            raise SnapshotError("local position is invalid")
        local[symbol] = quantity
    for order in orders_payload:
        if not isinstance(order, dict) or not order.get("id") or not order.get("status"):
            raise SnapshotError("Alpaca open order is invalid")
    return InventorySnapshot(
        len(orders_payload), len(broker), broker == local,
        tuple(sorted((symbol, format(quantity, "f")) for symbol, quantity in broker.items())),
    )
