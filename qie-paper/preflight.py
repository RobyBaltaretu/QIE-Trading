#!/usr/bin/env python3
"""Deterministic preflight for one QIE Alpaca paper submission."""

import datetime
import importlib.util
from pathlib import Path
import hashlib
import hmac
import json
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NamedTuple


_window_spec = importlib.util.spec_from_file_location(
    "qie_session_window", Path(__file__).resolve().parents[1] / "qie-research" / "session_window.py")
session_window = importlib.util.module_from_spec(_window_spec)
_window_spec.loader.exec_module(session_window)


PREFLIGHT_SCHEMA = "qie.paper-preflight.v3"


class PreflightError(ValueError):
    pass


class PreflightStatus(str, Enum):
    READY = "READY"
    NOT_READY = "NOT_READY"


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


class DataHealth(NamedTuple):
    feed: str
    stream_connected: bool
    gaps_open: int
    last_event_at: datetime.datetime
    maximum_age_seconds: int
    calendar_hash: str


class LocalBrokerState(NamedTuple):
    unresolved_submission_count: int
    open_order_count: int
    local_position_count: int
    broker_position_count: int
    positions_match: bool
    kill_switch: bool


class PreflightInput(NamedTuple):
    recommendation_hash: str
    recommendation_status: str
    symbol: str
    expires_at: datetime.datetime
    expected_notional_usd: str
    credentials_present: bool
    execution_config_valid: bool
    account: AccountSnapshot
    asset: AssetSnapshot
    clock: ClockSnapshot
    data_health: DataHealth
    broker_state: LocalBrokerState
    quantity: str


class PreflightReport(NamedTuple):
    schema_version: str
    recommendation_hash: str
    evaluated_at: datetime.datetime
    status: PreflightStatus
    reasons: tuple
    preview_only: bool
    report_hash: str
    response_hashes: tuple = ()
    input_hash: str = ""
    release_hash: str = ""
    signature: str = ""


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise PreflightError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise PreflightError("%s is not finite" % name)
    return result


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _hash(value):
    def convert(item):
        if isinstance(item, datetime.datetime):
            return item.isoformat()
        if isinstance(item, Enum):
            return item.value
        if isinstance(item, tuple) and hasattr(item, "_fields"):
            return {key: convert(getattr(item, key)) for key in item._fields}
        if isinstance(item, (tuple, list)):
            return [convert(part) for part in item]
        if isinstance(item, dict):
            return {str(key): convert(part) for key, part in item.items()}
        return item
    return hashlib.sha256(json.dumps(
        convert(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def evaluate_preflight(item, now, preview_only=False):
    if not isinstance(item, PreflightInput) or not isinstance(preview_only, bool):
        raise PreflightError("preflight input is invalid")
    now, expires = _utc(now), _utc(item.expires_at)
    account_at = _utc(item.account.captured_at)
    asset_at = _utc(item.asset.captured_at)
    clock_at, next_close = _utc(item.clock.captured_at), _utc(item.clock.next_close)
    last_event = _utc(item.data_health.last_event_at)
    if (None in (now, expires, account_at, asset_at, clock_at, next_close, last_event)
            or not _is_hash(item.recommendation_hash)
            or not all(_is_hash(value) for value in (
                item.account.source_hash, item.asset.source_hash,
                item.clock.source_hash, item.data_health.calendar_hash))
            or not all(isinstance(value, bool) for value in (
                item.credentials_present, item.execution_config_valid,
                item.account.trading_blocked, item.account.account_blocked,
                item.account.trade_suspended_by_user, item.asset.active,
                item.asset.tradable, item.asset.fractionable, item.clock.is_open,
                item.data_health.stream_connected, item.broker_state.positions_match,
                item.broker_state.kill_switch))):
        raise PreflightError("preflight provenance or types are invalid")
    counters = (
        item.data_health.gaps_open, item.data_health.maximum_age_seconds,
        item.broker_state.unresolved_submission_count,
        item.broker_state.open_order_count,
        item.broker_state.local_position_count,
        item.broker_state.broker_position_count,
    )
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in counters):
        raise PreflightError("preflight counters are invalid")
    buying_power = _decimal(item.account.buying_power_usd, "buying power")
    expected_notional = _decimal(item.expected_notional_usd, "expected notional")
    reasons = []
    checks = (
        (item.recommendation_status == "READY_FOR_OWNER_PAPER_APPROVAL" or
         (preview_only and item.recommendation_status == "PREVIEW_ONLY"), "RECOMMENDATION_NOT_READY"),
        (now < expires, "RECOMMENDATION_EXPIRED"),
        (item.credentials_present, "CREDENTIALS_MISSING"),
        (item.execution_config_valid, "EXECUTION_CONFIG_DISABLED"),
        (item.account.endpoint_host == "paper-api.alpaca.markets", "NOT_PAPER_ENDPOINT"),
        (item.account.account_status == "ACTIVE", "ACCOUNT_NOT_ACTIVE"),
        (not item.account.trading_blocked and not item.account.account_blocked
         and not item.account.trade_suspended_by_user, "ACCOUNT_BLOCKED"),
        (0 <= (now - account_at).total_seconds() <= 30, "ACCOUNT_SNAPSHOT_STALE"),
        (buying_power >= expected_notional > 0, "BUYING_POWER_INSUFFICIENT"),
        (item.asset.symbol.strip().upper() == item.symbol.strip().upper(), "ASSET_SYMBOL_MISMATCH"),
        (_decimal(item.quantity, "quantity") == 1, "ONE_SHARE_LIMIT"),
        (item.asset.active and item.asset.tradable
         and item.asset.asset_class == "us_equity", "ASSET_NOT_ELIGIBLE"),
        (0 <= (now - asset_at).total_seconds() <= 300, "ASSET_SNAPSHOT_STALE"),
        (item.clock.is_open and next_close > expires, "MARKET_NOT_OPEN_THROUGH_EXPIRY"),
        (expires <= session_window.from_close(next_close).entry_cutoff, "ENTRY_WINDOW_CLOSED"),
        (0 <= (now - clock_at).total_seconds() <= 10, "CLOCK_SNAPSHOT_STALE"),
        (item.data_health.feed == "IEX" and item.data_health.stream_connected,
         "DATA_FEED_UNHEALTHY"),
        (item.data_health.gaps_open == 0, "DATA_GAPS_OPEN"),
        (0 <= (now - last_event).total_seconds() <= item.data_health.maximum_age_seconds,
         "DATA_STALE"),
        (item.broker_state.unresolved_submission_count == 0, "SUBMISSION_UNKNOWN_EXISTS"),
        (item.broker_state.open_order_count == 0, "OPEN_ORDER_EXISTS"),
        (item.broker_state.positions_match, "POSITION_RECONCILIATION_FAILED"),
        (item.broker_state.local_position_count == 0
         and item.broker_state.broker_position_count == 0, "POSITION_ALREADY_OPEN"),
        (not item.broker_state.kill_switch, "KILL_SWITCH_ACTIVE"),
    )
    reasons.extend(reason for passed, reason in checks if not passed)
    status = PreflightStatus.READY if not reasons else PreflightStatus.NOT_READY
    projection = {
        "schema_version": PREFLIGHT_SCHEMA,
        "recommendation_hash": item.recommendation_hash,
        "evaluated_at": now,
        "status": status,
        "reasons": tuple(reasons) if reasons else ("ALL_PAPER_PREFLIGHT_CHECKS_PASSED",),
        "preview_only": preview_only,
    }
    return PreflightReport(*projection.values(), _hash(projection))


def _mac(report, key):
    if not isinstance(key, bytes) or len(key) < 32:
        raise PreflightError("preflight authentication key required")
    derived = hmac.digest(key, b"QIE/preflight/v3", "sha256")
    return hmac.digest(derived, _hash(report._replace(signature="")).encode("ascii"),
                       "sha256").hex()


def attest(item, now, preview_only, release, response_hashes, key):
    """Only the collector signs. Evaluate from the snapshots, never a caller's verdict."""
    hashes = tuple(response_hashes)
    if (len(hashes) != 5 or not all(_is_hash(value) for value in hashes)
            or hashes[:3] != (item.account.source_hash, item.asset.source_hash, item.clock.source_hash)
            or item.recommendation_hash != release.recommendation_hash
            or item.symbol != release.symbol or item.expires_at != release.expires_at
            or item.recommendation_status != release.status
            or item.quantity != release.quantity
            or _decimal(item.expected_notional_usd, "notional") !=
            _decimal(release.entry_price, "entry") * _decimal(release.quantity, "quantity")):
        raise PreflightError("preflight evidence does not match release")
    report = evaluate_preflight(item, now, preview_only)._replace(
        response_hashes=hashes, input_hash=_hash(item), release_hash=_hash(release))
    return report._replace(signature=_mac(report, key))


def validate_report(report, release=None, key=None):
    if not isinstance(report, PreflightReport) or report.schema_version != PREFLIGHT_SCHEMA:
        raise PreflightError("unsupported preflight report")
    if (release is None or report.release_hash != _hash(release)
            or len(report.response_hashes) != 5 or not _is_hash(report.input_hash)
            or not _is_hash(report.signature) or not report.signature.isascii()
            or not hmac.compare_digest(report.signature, _mac(report, key))):
        raise PreflightError("unauthenticated preflight report")
    return True
