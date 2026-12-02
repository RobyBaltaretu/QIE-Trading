#!/usr/bin/env python3
"""Restart reconciliation for all non-terminal QIE paper intents."""

from typing import NamedTuple


class RecoveryError(RuntimeError):
    pass


class RecoveryItem(NamedTuple):
    intent_id: str
    before: str
    after: str
    bracket_status: str


def reconcile_all(connection, config, credentials, sender, now, modules):
    results = []
    terminal = {"PREPARED", "CANCELED", "REJECTED"}
    for initial in modules["oms"].list_states(connection):
        if initial.status.value in terminal:
            continue
        state = initial
        if state.status.value in {"SUBMITTING", "SUBMISSION_UNKNOWN"}:
            state = modules["execution"].reconcile_unknown(
                state.intent.intent_id, config, credentials, modules["oms"],
                modules["alpaca_client"], connection, sender, now,
            )
        if state.broker_order_id is not None and state.status.value not in {"CANCELED", "REJECTED"}:
            state = modules["execution"].reconcile_bracket(
                state.intent.intent_id, config, credentials, modules["oms"],
                modules["alpaca_client"], modules["bracket_reconciliation"],
                connection, sender, now,
            )
        results.append(RecoveryItem(
            state.intent.intent_id, initial.status.value, state.status.value,
            state.bracket_status,
        ))
    return tuple(results)
