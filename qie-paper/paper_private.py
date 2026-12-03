#!/usr/bin/env python3
"""Authenticated GET-only projection of Alpaca Paper account and inventory."""

import datetime
from decimal import Decimal, InvalidOperation


class PaperPrivateError(ValueError):
    pass


def _number(value, optional=False):
    if value is None and optional:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise PaperPrivateError("broker number is invalid") from exc
    if not number.is_finite():
        raise PaperPrivateError("broker number is invalid")
    return format(number, "f")


def _symbol(value):
    if (not isinstance(value, str) or not value or len(value) > 16
            or not value.replace(".", "").isalnum()):
        raise PaperPrivateError("broker symbol is invalid")
    return value.upper()


def _date(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise PaperPrivateError("broker date is invalid")
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PaperPrivateError("broker date is invalid") from exc
    if parsed.tzinfo is None:
        raise PaperPrivateError("broker date has no timezone")
    return parsed.astimezone(datetime.timezone.utc).isoformat()


def capture(secret_path, modules, now):
    if not isinstance(now, datetime.datetime) or now.tzinfo is None:
        raise PaperPrivateError("broker read clock is invalid")
    credentials = modules["secret_store"].load(
        secret_path, modules["config"].Credentials)
    config = modules["config"].research_network_config(True)
    requests = [modules["alpaca_client"].account_request(),
                modules["alpaca_client"].clock_request(),
                modules["alpaca_client"].orders_request(),
                modules["alpaca_client"].positions_request()]
    if any(item.method != "GET" for item in requests):
        raise PaperPrivateError("private broker read requires GET only")
    responses = [modules["alpaca_client"].execute(
        config, credentials, item, modules["alpaca_client"].urllib_sender)
        for item in requests]
    account = modules["snapshots"].parse_account(
        responses[0].payload, now, responses[0].response_hash)
    clock = modules["snapshots"].parse_clock(
        responses[1].payload, now, responses[1].response_hash)
    orders, positions = responses[2].payload, responses[3].payload
    if (not isinstance(orders, list) or not isinstance(positions, list)
            or len(orders) > 100 or len(positions) > 100):
        raise PaperPrivateError("broker inventory is invalid or too large")
    assets = []
    for row in positions:
        if not isinstance(row, dict):
            raise PaperPrivateError("broker position is invalid")
        assets.append({
            "symbol": _symbol(row.get("symbol")),
            "quantity": _number(row.get("qty")),
            "avg_entry_price_usd": _number(row.get("avg_entry_price"), True),
            "current_price_usd": _number(row.get("current_price"), True),
            "market_value_usd": _number(row.get("market_value"), True),
            "unrealized_pl_usd": _number(row.get("unrealized_pl"), True),
        })
    if len({item["symbol"] for item in assets}) != len(assets):
        raise PaperPrivateError("broker positions are duplicated")
    open_orders = []
    for row in orders:
        if not isinstance(row, dict) or not str(row.get("id", "")):
            raise PaperPrivateError("broker open order is invalid")
        open_orders.append({
            "symbol": _symbol(row.get("symbol")),
            "side": str(row.get("side", ""))[:16],
            "status": str(row.get("status", ""))[:32],
            "quantity": _number(row.get("qty"), True),
            "filled_quantity": _number(row.get("filled_qty"), True),
            "limit_price_usd": _number(row.get("limit_price"), True),
            "submitted_at": _date(row.get("submitted_at")),
        })
    return {
        "captured_at": now.astimezone(datetime.timezone.utc).isoformat(),
        "source": "ALPACA_PAPER_GET",
        "account": {
            "status": account.account_status,
            "trading_blocked": account.trading_blocked,
            "account_blocked": account.account_blocked,
            "buying_power_usd": account.buying_power_usd,
            "cash_usd": _number(responses[0].payload.get("cash"), True),
            "equity_usd": _number(responses[0].payload.get("equity"), True),
        },
        "market": {"regular_open": clock.is_open,
                   "next_close": clock.next_close.isoformat()},
        "positions": assets,
        "open_orders": open_orders,
    }
