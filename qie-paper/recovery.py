#!/usr/bin/env python3
"""Restart reconciliation for all non-terminal QIE paper intents."""

from decimal import Decimal
from typing import NamedTuple


class RecoveryError(RuntimeError):
    pass


class RecoveryItem(NamedTuple):
    intent_id: str
    before: str
    after: str
    bracket_status: str


def reconcile_all(connection, config, credentials, sender, now, modules, *, runtime=None, evidence=None):
    results = []
    terminal = {"PREPARED", "REJECTED"}
    for initial in modules["oms"].list_states(connection):
        if initial.status.value in terminal:
            continue
        state = initial
        if state.status.value in {"SUBMITTING", "SUBMISSION_UNKNOWN"}:
            state = modules["execution"].reconcile_unknown(
                state.intent.intent_id, config, credentials, modules["oms"],
                modules["alpaca_client"], connection, sender, now,
            )
        # Regular US equity sessions fit within one UTC date.
        if state.status.value == "CANCELED" and state.intent.expires_at.date() != now.astimezone(
                state.intent.expires_at.tzinfo).date():
            continue
        if state.status.value in {"PENDING_CANCEL", "CANCELED"}:
            state = modules["execution"].confirm_entry_cancel(
                state.intent.intent_id, config, credentials, modules["oms"],
                modules["alpaca_client"], connection, sender, now,
            )
        if state.broker_order_id is not None and state.status.value not in {"CANCELED", "REJECTED", "PENDING_CANCEL"}:
            state = modules["execution"].reconcile_bracket(
                state.intent.intent_id, config, credentials, modules["oms"],
                modules["alpaca_client"], modules["bracket_reconciliation"],
                connection, sender, now,
            )
        if runtime is not None and any(Decimal(leg.filled_quantity) for leg in state.bracket_legs):
            modules["settlement"].settle(runtime, modules, state.intent.intent_id,
                                         evidence.get(state.intent.intent_id) if isinstance(evidence, dict) else evidence, now)
        results.append(RecoveryItem(
            state.intent.intent_id, initial.status.value, state.status.value,
            state.bracket_status,
        ))
    return tuple(results)
