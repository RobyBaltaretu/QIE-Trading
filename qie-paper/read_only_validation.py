#!/usr/bin/env python3
"""Redacted, GET-only Alpaca Paper connectivity and inventory validation."""

import datetime
import hashlib
import json
from typing import NamedTuple


class ReadOnlyValidationError(RuntimeError):
    pass


class ValidationReport(NamedTuple):
    status: str
    captured_at: datetime.datetime
    account_status: str
    account_blocked: bool
    market_open: bool
    next_close: datetime.datetime
    assets: tuple
    open_order_count: int
    broker_position_count: int
    positions_match: bool
    evidence_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def collect(credentials, symbols, config, sender, client_module,
            snapshots_module, now, local_positions=()):
    now = _utc(now)
    symbols = tuple(sorted(set(str(symbol).strip().upper() for symbol in symbols)))
    if (now is None or not symbols or len(symbols) > 25
            or any(not symbol.replace(".", "").isalnum() for symbol in symbols)
            or config.mode != "RESEARCH_ONLY" or config.network_enabled is not True
            or config.owner_paper_authorized is not False
            or config.live_trading_forbidden is not True):
        raise ReadOnlyValidationError("read-only Alpaca validation input is invalid")
    requests = [client_module.account_request(), client_module.clock_request(),
                client_module.orders_request(), client_module.positions_request()]
    requests.extend(client_module.asset_request(symbol) for symbol in symbols)
    if any(request.method != "GET" for request in requests):
        raise ReadOnlyValidationError("read-only validation attempted a mutation")
    responses = [client_module.execute(config, credentials, request, sender)
                 for request in requests]
    account = snapshots_module.parse_account(
        responses[0].payload, now, responses[0].response_hash,
    )
    clock = snapshots_module.parse_clock(
        responses[1].payload, now, responses[1].response_hash,
    )
    inventory = snapshots_module.parse_inventory(
        responses[2].payload, responses[3].payload, tuple(local_positions),
    )
    assets = tuple(snapshots_module.parse_asset(
        response.payload, now, response.response_hash,
    ) for response in responses[4:])
    if tuple(asset.symbol for asset in assets) != symbols:
        raise ReadOnlyValidationError("Alpaca asset responses do not match request")
    account_blocked = (account.trading_blocked or account.account_blocked
                       or account.trade_suspended_by_user)
    assets_ready = all(asset.active and asset.tradable and asset.asset_class == "us_equity"
                       for asset in assets)
    status = ("READ_ONLY_OK" if account.account_status == "ACTIVE"
              and not account_blocked and assets_ready
              and inventory.open_order_count == 0 and inventory.positions_match
              else "READ_ONLY_REVIEW_REQUIRED")
    evidence = {
        "captured_at": now.isoformat(), "symbols": symbols,
        "response_hashes": [response.response_hash for response in responses],
        "status": status,
    }
    evidence_hash = hashlib.sha256(json.dumps(
        evidence, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    return ValidationReport(
        status, now, account.account_status, account_blocked,
        clock.is_open, clock.next_close,
        tuple((asset.symbol, asset.active, asset.tradable, asset.asset_class)
              for asset in assets),
        inventory.open_order_count, inventory.broker_position_count,
        inventory.positions_match, evidence_hash,
    )


def redacted_dict(report):
    if not isinstance(report, ValidationReport):
        raise ReadOnlyValidationError("validation report is invalid")
    return {
        "status": report.status,
        "captured_at": report.captured_at.isoformat(),
        "account_status": report.account_status,
        "account_blocked": report.account_blocked,
        "market_open": report.market_open,
        "next_close": report.next_close.isoformat(),
        "assets": [{"symbol": item[0], "active": item[1],
                    "tradable": item[2], "asset_class": item[3]}
                   for item in report.assets],
        "open_order_count": report.open_order_count,
        "broker_position_count": report.broker_position_count,
        "positions_match": report.positions_match,
        "evidence_hash": report.evidence_hash,
    }
