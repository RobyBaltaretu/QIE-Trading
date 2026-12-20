#!/usr/bin/env python3
"""Local SQLite/WAL runtime composition and dashboard projection for QIE paper."""

import os
import sqlite3
from pathlib import Path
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
    "credentials_ready", "fx_ready", "dataset_ready", "stream_ready",
    "strategy_certified", "preflight_ready", "owner_authorized",
)


def default_root():
    """Resolve the OS account, never an inherited environment override."""
    if os.name == "nt":
        import ctypes
        folder = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, folder) != 0 or not folder.value:
            raise RuntimeError("local application data folder is unavailable")
        base = Path(folder.value)
    else:
        import pwd
        base = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "share"
    return str(base.resolve() / "QIE" / "runtime")


def operator_root(requested):
    fixed = Path(default_root())
    if requested is not None and Path(requested).absolute() != fixed:
        raise RuntimeError("alternate operator runtime root prohibited")
    if fixed.resolve() != fixed:
        raise RuntimeError("redirected operator runtime root prohibited")
    return str(fixed)


def _identity(connection):
    if not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='qie_runtime_identity'"
    ).fetchone():
        return None
    row = connection.execute("SELECT identity FROM qie_runtime_identity WHERE id=1").fetchone()
    if not row or not isinstance(row[0], str) or len(row[0]) != 64:
        raise RuntimeError("invalid runtime identity")
    return row[0]


def _verify_pair(oms, risk, *, initialize=False):
    left, right = _identity(oms), _identity(risk)
    if left != right:
        raise RuntimeError("risk ledger and OMS identity mismatch")
    if left is not None:
        return
    if not initialize or oms.execute("SELECT 1 FROM paper_oms_events LIMIT 1").fetchone():
        raise RuntimeError("unanchored runtime requires manual reconciliation")
    # Interrupted initialization must block reopening, never generate a replacement pair.
    identity = os.urandom(32).hex()
    for connection in (risk, oms):
        connection.execute("CREATE TABLE qie_runtime_identity (id INTEGER PRIMARY KEY CHECK(id=1), "
                           "identity TEXT NOT NULL)")
        connection.execute("INSERT INTO qie_runtime_identity VALUES (1, ?)", (identity,))


def _legacy_paper_activity(root):
    for filename, table in (
            ("risk.sqlite3", "paper_risk_events"),
            ("reservations.sqlite3", "paper_risk_reservations"),
            ("oms.sqlite3", "paper_oms_events")):
        path = os.path.join(root, filename)
        if not os.path.isfile(path):
            continue
        connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            connection.execute("PRAGMA query_only=ON")
            if connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                return True
        finally:
            connection.close()
    return False


def open_runtime(root, oms_module, reservations_module, risk_module,
                 audit_module, performance_module):
    root = os.path.abspath(os.fspath(root))
    os.makedirs(root, exist_ok=True)
    risk_path = os.path.join(root, "risk.sqlite3")
    marker = None
    if os.path.isfile(risk_path):
        connection = sqlite3.connect(Path(risk_path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            marker = connection.execute(
                "SELECT schema_version,capital_minor FROM paper_risk_policy WHERE id=1"
            ).fetchone()
        except sqlite3.DatabaseError:
            marker = None
        finally:
            connection.close()
    if marker is None and _legacy_paper_activity(root):
        raise RuntimeError("legacy paper activity requires explicit policy migration")
    if marker is not None and marker != (risk_module.POLICY_SCHEMA, risk_module.CAPITAL_MINOR):
        if (Path(root).parent / "evidence" / "anchors" / "risk.head").exists():
            raise RuntimeError("existing signed history requires explicit policy migration")
        if _legacy_paper_activity(root):
            raise RuntimeError("nonempty paper activity requires explicit policy migration")
    connections = []
    try:
        for module, name in ((oms_module, "oms"), (reservations_module, "reservations"),
                             (risk_module, "risk"), (audit_module, "audit"),
                             (performance_module, "performance")):
            connections.append(module.connect(os.path.join(root, name + ".sqlite3")))
        _verify_pair(connections[0], connections[2], initialize=True)
        return RuntimeConnections(root, *connections)
    except Exception:
        for connection in connections:
            connection.close()
        raise


def close_runtime(runtime):
    for connection in runtime[1:]:
        connection.close()


def open_read_connection(path, begin_snapshot=True, *, factory=sqlite3.Connection):
    """Open an existing ledger without schema writes; optionally pin a snapshot."""
    if not os.path.isfile(path):
        raise RuntimeError("runtime ledger is unavailable")
    connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro",
                                 uri=True, timeout=5, factory=factory)
    try:
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA query_only=ON")
        if begin_snapshot:
            connection.execute("BEGIN")
        return connection
    except Exception:
        connection.close()
        raise


def open_read_runtime(root, *, risk_module=None, anchor=None):
    """Use thread-local read connections for concurrent dashboard requests."""
    root = os.path.abspath(os.fspath(root))
    connections = []
    try:
        for name in ("oms", "reservations", "risk", "audit", "performance"):
            path = os.path.join(root, name + ".sqlite3")
            if name == "risk" and anchor is not None:
                connections.append(open_read_connection(path, factory=risk_module.RiskConnection))
                risk_module.bind_anchor(connections[-1], anchor)
            else:
                connections.append(open_read_connection(path))
        _verify_pair(connections[0], connections[2])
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
    if any(state.bracket_status == "CLOSED" and not runtime.risk.execute(
            "SELECT 1 FROM paper_risk_events WHERE event_type='SETTLEMENT' "
            "AND json_extract(payload_json,'$.recommendation_hash')=?",
            (state.intent.recommendation_hash,)).fetchone() for state in oms_states):
        blockers.append("UNSETTLED_EXIT")
    if any(state.status.value == "PENDING_CANCEL" for state in oms_states):
        blockers.append("ENTRY_CANCEL_UNCONFIRMED")
    if any(state.broker_status == "filled" and state.status.value == "PARTIALLY_FILLED"
           for state in oms_states):
        blockers.append("ENTRY_FILL_RECONCILIATION_REQUIRED")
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
        "price_ceiling_usd": risk_module.policy.MAX_USD_NOTIONAL_PER_SYMBOL,
        "limits": {
            "capital_minor": risk_module.CAPITAL_MINOR,
            "trade_risk_minor": 100,
            "open_risk_minor": 200,
            "gross_exposure_minor": risk_module.policy.GROSS_MINOR,
            "sector_exposure_minor": risk_module.policy.SECTOR_MINOR,
            "symbol_exposure_minor": risk_module.policy.SYMBOL_MINOR,
            "daily_loss_minor": 300,
            "weekly_loss_minor": 600,
            "drawdown_pause_minor": 1_000,
            "hard_stop_minor": 2_000,
        },
        "blockers": sorted(set(blockers)),
    }
