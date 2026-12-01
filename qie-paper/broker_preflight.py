#!/usr/bin/env python3
"""Collect Alpaca paper state and build a hash-bound QIE preflight report."""

from decimal import Decimal, InvalidOperation


class BrokerPreflightError(ValueError):
    pass


def _notional_usd(release):
    try:
        entry = Decimal(str(release.entry_price))
        quantity = Decimal(str(release.quantity))
    except (InvalidOperation, TypeError) as exc:
        raise BrokerPreflightError("release notional is invalid") from exc
    result = entry * quantity
    if not result.is_finite() or result <= 0:
        raise BrokerPreflightError("release notional is invalid")
    return format(result, "f")


def collect(release, credentials, config, data_health, local_positions,
            unresolved_submission_count, kill_switch, now, sender,
            client_module, snapshots_module, preflight_module):
    if (release.status != "READY_FOR_OWNER_PAPER_APPROVAL"
            or not isinstance(unresolved_submission_count, int)
            or isinstance(unresolved_submission_count, bool)
            or unresolved_submission_count < 0
            or not isinstance(kill_switch, bool)):
        raise BrokerPreflightError("broker preflight input is invalid")
    local_positions = tuple(local_positions)
    requests = (
        client_module.account_request(), client_module.asset_request(release.symbol),
        client_module.clock_request(), client_module.orders_request(),
        client_module.positions_request(),
    )
    responses = tuple(client_module.execute(
        config, credentials, request, sender,
    ) for request in requests)
    account = snapshots_module.parse_account(
        responses[0].payload, now, responses[0].response_hash,
    )
    asset = snapshots_module.parse_asset(
        responses[1].payload, now, responses[1].response_hash,
    )
    clock = snapshots_module.parse_clock(
        responses[2].payload, now, responses[2].response_hash,
    )
    inventory = snapshots_module.parse_inventory(
        responses[3].payload, responses[4].payload, local_positions,
    )
    item = preflight_module.PreflightInput(
        release.recommendation_hash, release.status, release.symbol,
        release.expires_at, _notional_usd(release), True,
        config.mode == "PAPER" and config.network_enabled
        and config.owner_paper_authorized and config.live_trading_forbidden,
        account, asset, clock, data_health,
        preflight_module.LocalBrokerState(
            unresolved_submission_count, inventory.open_order_count,
            len(local_positions), inventory.broker_position_count,
            inventory.positions_match, kill_switch,
        ),
    )
    return preflight_module.evaluate_preflight(item, now)
