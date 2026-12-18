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
            client_module, snapshots_module, preflight_module, preview_only=False,
            clock=None, *, signing_key=None):
    if ((release.status != "READY_FOR_OWNER_PAPER_APPROVAL"
         and not (preview_only is True and release.status == "PREVIEW_ONLY"))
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
    clock = clock or (lambda: now)
    responses, received_at = [], []
    for request in requests:
        responses.append(client_module.execute(config, credentials, request, sender))
        received_at.append(clock())
    account = snapshots_module.parse_account(
        responses[0].payload, received_at[0], responses[0].response_hash,
    )
    asset = snapshots_module.parse_asset(
        responses[1].payload, received_at[1], responses[1].response_hash,
    )
    broker_clock = snapshots_module.parse_clock(
        responses[2].payload, received_at[2], responses[2].response_hash,
    )
    inventory = snapshots_module.parse_inventory(
        responses[3].payload, responses[4].payload, local_positions,
    )
    item = preflight_module.PreflightInput(
        release.recommendation_hash, release.status, release.symbol,
        release.expires_at, _notional_usd(release), True,
        config.network_enabled and config.live_trading_forbidden
        and (preview_only or (config.mode == "PAPER" and config.owner_paper_authorized)),
        account, asset, broker_clock, data_health,
        preflight_module.LocalBrokerState(
            unresolved_submission_count, inventory.open_order_count,
            len(local_positions), inventory.broker_position_count,
            inventory.positions_match, kill_switch,
        ),
        quantity=release.quantity,
    )
    if signing_key is None:
        return preflight_module.evaluate_preflight(item, clock(), preview_only)
    return preflight_module.attest(item, clock(), preview_only, release,
                                  tuple(r.response_hash for r in responses), signing_key)
