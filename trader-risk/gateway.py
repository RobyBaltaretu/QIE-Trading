#!/usr/bin/env python3
"""Deterministic, research-only QIE Risk Gateway core.

This module has no I/O, network, broker, credential, or order-submission
capability.  Inputs and outputs are immutable tuples so the exact snapshot
evaluated by the gateway cannot be changed after a verdict is produced.
"""

import datetime
import hashlib
import json
import math
from enum import Enum
from typing import NamedTuple, Optional, Tuple


SCHEMA_VERSION = "qie.risk-snapshot.v1"
RESEARCH_ONLY = "RESEARCH_ONLY"


class Verdict(str, Enum):
    PASS_RESEARCH = "PASS_RESEARCH"
    PASS_PAPER = "PASS_PAPER"  # Reserved by contract; never emitted in v1.
    NO_TRADE = "NO_TRADE"
    BLOCK = "BLOCK"


class ReasonCode(str, Enum):
    OK_RESEARCH = "OK_RESEARCH"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    MODE_NOT_ALLOWED = "MODE_NOT_ALLOWED"
    KILL_SWITCH_ACTIVE = "KILL_SWITCH_ACTIVE"
    NUMERIC_INVALID = "NUMERIC_INVALID"
    SYMBOL_MISMATCH = "SYMBOL_MISMATCH"
    TIMESTAMP_INVALID = "TIMESTAMP_INVALID"
    QUOTE_FUTURE = "QUOTE_FUTURE"
    QUOTE_STALE = "QUOTE_STALE"
    SPREAD_INVALID = "SPREAD_INVALID"
    SESSION_CLOSED = "SESSION_CLOSED"
    TRADING_HALTED = "TRADING_HALTED"
    DAILY_RISK_UNKNOWN = "DAILY_RISK_UNKNOWN"
    EVIDENCE_INSUFFICIENT = "EVIDENCE_INSUFFICIENT"
    STOP_INVALIDATED = "STOP_INVALIDATED"
    TARGET_EXHAUSTED = "TARGET_EXHAUSTED"


class QuoteSnapshot(NamedTuple):
    symbol: str
    bid: float
    ask: float
    event_time: datetime.datetime
    received_time: datetime.datetime
    source: str
    trading_status: str = "OPEN"


class RiskSnapshot(NamedTuple):
    schema_version: str
    snapshot_id: str
    mode: str
    now: datetime.datetime
    symbol: str
    side: str
    entry: float
    stop: float
    target: float
    quote: QuoteSnapshot
    session_open: bool
    daily_risk_known: bool
    evidence_approved: bool
    kill_switch: bool = False


class GatewayDecision(NamedTuple):
    verdict: Verdict
    reason_codes: Tuple[ReasonCode, ...]
    snapshot_hash: str
    evaluated_price: Optional[float]
    issued_at: datetime.datetime
    expires_at: Optional[datetime.datetime]


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _finite_positive(*values):
    return all(isinstance(value, (int, float)) and not isinstance(value, bool)
               and math.isfinite(float(value)) and float(value) > 0 for value in values)


def snapshot_hash(snapshot):
    """Stable hash of every field used by the v1 decision."""
    quote = snapshot.quote
    payload = {
        "daily_risk_known": snapshot.daily_risk_known,
        "entry": snapshot.entry,
        "evidence_approved": snapshot.evidence_approved,
        "kill_switch": snapshot.kill_switch,
        "mode": snapshot.mode,
        "now": snapshot.now.isoformat() if isinstance(snapshot.now, datetime.datetime) else repr(snapshot.now),
        "quote": {
            "ask": quote.ask,
            "bid": quote.bid,
            "event_time": quote.event_time.isoformat() if isinstance(quote.event_time, datetime.datetime) else repr(quote.event_time),
            "received_time": quote.received_time.isoformat() if isinstance(quote.received_time, datetime.datetime) else repr(quote.received_time),
            "source": quote.source,
            "symbol": quote.symbol,
            "trading_status": quote.trading_status,
        },
        "schema_version": snapshot.schema_version,
        "session_open": snapshot.session_open,
        "side": snapshot.side,
        "symbol": snapshot.symbol,
        "snapshot_id": snapshot.snapshot_id,
        "stop": snapshot.stop,
        "target": snapshot.target,
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _decision(snapshot, verdict, reasons, price=None, expires_at=None):
    try:
        digest = snapshot_hash(snapshot)
    except (TypeError, ValueError):
        digest = "INVALID"
    issued = _utc(snapshot.now) or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)
    return GatewayDecision(verdict, tuple(reasons), digest, price, issued, expires_at)


def evaluate(snapshot, ttl_seconds=900):
    """Evaluate one immutable snapshot; never emits PASS_PAPER or an order."""
    if snapshot.schema_version != SCHEMA_VERSION:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.SCHEMA_INVALID,))
    if snapshot.mode != RESEARCH_ONLY:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.MODE_NOT_ALLOWED,))
    if snapshot.kill_switch:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.KILL_SWITCH_ACTIVE,))
    if not _finite_positive(snapshot.entry, snapshot.stop, snapshot.target,
                            snapshot.quote.bid, snapshot.quote.ask, ttl_seconds):
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.NUMERIC_INVALID,))
    symbol = str(snapshot.symbol).strip().upper()
    if not symbol or symbol != str(snapshot.quote.symbol).strip().upper():
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.SYMBOL_MISMATCH,))

    now = _utc(snapshot.now)
    event_time = _utc(snapshot.quote.event_time)
    received_time = _utc(snapshot.quote.received_time)
    if now is None or event_time is None or received_time is None:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.TIMESTAMP_INVALID,))
    if event_time > received_time or received_time > now or event_time > now:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.QUOTE_FUTURE,))
    expires_at = event_time + datetime.timedelta(seconds=float(ttl_seconds))
    if now > expires_at:
        return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.QUOTE_STALE,), expires_at=expires_at)
    if snapshot.quote.bid >= snapshot.quote.ask:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.SPREAD_INVALID,), expires_at=expires_at)
    if not snapshot.session_open:
        return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.SESSION_CLOSED,), expires_at=expires_at)
    if str(snapshot.quote.trading_status).upper() != "OPEN":
        return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.TRADING_HALTED,), expires_at=expires_at)
    if not snapshot.daily_risk_known:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.DAILY_RISK_UNKNOWN,), expires_at=expires_at)
    if not snapshot.evidence_approved:
        return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.EVIDENCE_INSUFFICIENT,), expires_at=expires_at)

    side = str(snapshot.side).upper()
    if side == "LONG":
        price = float(snapshot.quote.ask)
        if not (snapshot.stop < snapshot.entry < snapshot.target):
            return _decision(snapshot, Verdict.BLOCK, (ReasonCode.NUMERIC_INVALID,), price, expires_at)
        if price <= float(snapshot.stop):
            return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.STOP_INVALIDATED,), price, expires_at)
        if price >= float(snapshot.target):
            return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.TARGET_EXHAUSTED,), price, expires_at)
    elif side == "SHORT":
        price = float(snapshot.quote.bid)
        if not (snapshot.target < snapshot.entry < snapshot.stop):
            return _decision(snapshot, Verdict.BLOCK, (ReasonCode.NUMERIC_INVALID,), price, expires_at)
        if price >= float(snapshot.stop):
            return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.STOP_INVALIDATED,), price, expires_at)
        if price <= float(snapshot.target):
            return _decision(snapshot, Verdict.NO_TRADE, (ReasonCode.TARGET_EXHAUSTED,), price, expires_at)
    else:
        return _decision(snapshot, Verdict.BLOCK, (ReasonCode.SCHEMA_INVALID,), expires_at=expires_at)

    return _decision(snapshot, Verdict.PASS_RESEARCH, (ReasonCode.OK_RESEARCH,), price, expires_at)
