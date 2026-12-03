#!/usr/bin/env python3
"""Local SQLite/WAL runtime composition and dashboard projection for QIE paper."""

import os
import sqlite3
from typing import NamedTuple


class RuntimeError(ValueError):
    pass


class RuntimeConnections(NamedTuple):
    root: str
    oms: object
    reservations: object
    risk: object
    audit: object
    performance: object


EXTERNAL_FLAGS = (
    "credentials_ready", "dataset_ready", "stream_ready",
    "strategy_certified", "preflight_ready", "owner_authorized",
)


def default_root(environment=None):
    environment = os.environ if environment is None else environment
    root = environment.get("LOCALAPPDATA")
    if not root:
        raise RuntimeError("LOCALAPPDATA is unavailable")
    return os.path.join(root, "QIE", "runtime")


def open_runtime(root, oms_module, reservations_module, risk_module,
                 audit_module, performance_module):
    root = os.path.abspath(os.fspath(root))
    os.makedirs(root, exist_ok=True)
    return RuntimeConnections(
        root,
        oms_module.connect(os.path.join(root, "oms.sqlite3")),
        reservations_module.connect(os.path.join(root, "reservations.sqlite3")),
        risk_module.connect(os.path.join(root, "risk.sqlite3")),
        audit_module.connect(os.path.join(root, "audit.sqlite3")),
        performance_module.connect(os.path.join(root, "performance.sqlite3")),
    )


def close_runtime(runtime):
    for connection in runtime[1:]:
        connection.close()


def open_read_runtime(root):
    """Use thread-local read connections for concurrent dashboard requests."""
    root = os.path.abspath(os.fspath(root))
    connections = []
    try:
        for name in ("oms", "reservations", "risk", "audit", "performance"):
            path = os.path.join(root, name + ".sqlite3")
            if not os.path.isfile(path):
                raise RuntimeError("runtime ledger is unavailable")
            connection = sqlite3.connect(path, timeout=5)
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA query_only=ON")
            connections.append(connection)
        return RuntimeConnections(root, *connections)
    except Exception:
        for connection in connections:
            connection.close()
        raise


def dashboard_state(runtime, external_flags, now, oms_module, risk_module,
                    audit_module, performance_module):
    if (not isinstance(external_flags, dict) or set(external_flags) != set(EXTERNAL_FLAGS)
            or not all(isinstance(value, bool) for value in external_flags.values())):
        raise RuntimeError("runtime external flags are incomplete")
    risk = risk_module.state(runtime.risk, now)
    oms_states = oms_module.list_states(runtime.oms)
    audit = audit_module.health(runtime.audit)
    performance = performance_module.progress(runtime.performance)
    blockers = [name for name, ready in external_flags.items() if not ready]
    if not risk.execution_allowed:
        blockers.extend(risk.reasons)
    unknown = sum(state.status.value == "SUBMISSION_UNKNOWN" for state in oms_states)
    if unknown:
        blockers.append("SUBMISSION_UNKNOWN")
    bracket_issues = sum(
        state.status.value != "PREPARED"
        and state.bracket_status in {"UNVERIFIED", "PROTECTION_ERROR"}
        for state in oms_states
    )
    if bracket_issues:
        blockers.append("BRACKET_PROTECTION_UNVERIFIED")
    readiness = "READY" if not blockers else "BLOCKED"
    if readiness == "READY":
        mode = "PAPER_READY"
    elif external_flags["owner_authorized"]:
        mode = "PAPER_AUTHORIZED_BLOCKED"
    else:
        mode = "RESEARCH_ONLY"
    return {
        "mode": mode,
        "readiness": readiness,
        "risk": {
            "equity_minor": risk.equity_minor,
            "daily_loss_minor": risk.daily_loss_minor,
            "weekly_loss_minor": risk.weekly_loss_minor,
            "drawdown_minor": risk.drawdown_minor,
            "kill_switch": risk.kill_switch,
            "head_hash": risk.head_hash,
        },
        "oms": {
            "intent_count": len(oms_states),
            "unknown_submission_count": unknown,
            "bracket_issue_count": bracket_issues,
            "states": [{"intent_id": state.intent.intent_id,
                        "symbol": state.intent.symbol,
                        "status": state.status.value,
                        "filled_quantity": state.filled_quantity,
                        "bracket_status": state.bracket_status,
                        "group_id": state.group_id}
                       for state in oms_states],
        },
        "data": {
            "dataset_ready": external_flags["dataset_ready"],
            "stream_ready": external_flags["stream_ready"],
            "strategy_certified": external_flags["strategy_certified"],
            "paper_sessions": performance.sessions_observed,
            "paper_sessions_remaining": performance.certification_sessions_remaining,
            "audit_events": audit.total_events,
        },
        "gates": dict(external_flags),
        "limits": {
            "capital_minor": 20_000,
            "trade_risk_minor": 100,
            "open_risk_minor": 200,
            "gross_exposure_minor": 16_000,
            "symbol_exposure_minor": 5_000,
            "daily_loss_minor": 300,
            "weekly_loss_minor": 600,
            "drawdown_pause_minor": 1_000,
            "hard_stop_minor": 2_000,
        },
        "blockers": sorted(set(blockers)),
    }
