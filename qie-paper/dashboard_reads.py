#!/usr/bin/env python3
"""Bounded, read-only projections for the local QIE terminal."""

import json
import os
import re
import sqlite3
from pathlib import Path


SYMBOL = re.compile(r"[A-Z][A-Z0-9.]{0,9}\Z")


def _read_only(path):
    if not os.path.isfile(path):
        return None
    connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def bars(root, symbol, stream_module, limit=240):
    if (not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol)
            or not isinstance(limit, int) or not 1 <= limit <= 240):
        raise ValueError("invalid bar request")
    connection = _read_only(os.path.join(root, "stream-health.sqlite3"))
    if connection is None:
        return {"symbol": symbol, "source": "local_stream_ledger",
                "verified": False, "head_hash": None, "unrepaired_gap_count": 0,
                "bars": []}
    try:
        connection.execute("BEGIN")
        head, unused_count = stream_module.verify(connection)
        rows = connection.execute(
            "SELECT minute,source,bar_json FROM minute_bars WHERE symbol=? "
            "ORDER BY minute DESC LIMIT ?", (symbol, limit),
        ).fetchall()
        gap_count = connection.execute(
            "SELECT COUNT(*) FROM stream_gaps WHERE symbol=? AND status='OPEN'",
            (symbol,),
        ).fetchone()[0]
        result = []
        for minute, source, value in reversed(rows):
            bar = json.loads(value)
            result.append({
                "timestamp": bar["timestamp"], "open": bar["open"],
                "high": bar["high"], "low": bar["low"],
                "close": bar["close"], "volume": bar["volume"],
                "source": source, "minute": minute,
            })
        return {"symbol": symbol, "source": "local_stream_ledger",
                "verified": True, "head_hash": head,
                "unrepaired_gap_count": gap_count, "bars": result}
    finally:
        connection.close()


def audit(root, audit_module, before=None, limit=40):
    if (before is not None and (not isinstance(before, int) or before <= 0)
            or not isinstance(limit, int) or not 1 <= limit <= 50):
        raise ValueError("invalid audit request")
    connection = _read_only(os.path.join(root, "audit.sqlite3"))
    if connection is None:
        return {"source": "local_paper_audit", "verified": False,
                "head_hash": None, "events": [], "next_before": None}
    try:
        connection.execute("BEGIN")
        head, unused_count = audit_module.verify(connection)
        where = "WHERE sequence<?" if before is not None else ""
        args = (before, limit + 1) if before is not None else (limit + 1,)
        rows = connection.execute(
            "SELECT sequence,run_id,component,severity,code,occurred_at,event_hash "
            "FROM paper_audit_events %s ORDER BY sequence DESC LIMIT ?" % where,
            args,
        ).fetchall()
        page = rows[:limit]
        return {"source": "local_paper_audit", "verified": True,
                "head_hash": head,
                "events": [dict(zip(
                    ("sequence", "run_id", "component", "severity", "code",
                     "occurred_at", "event_hash"), row,
                )) for row in page],
                "next_before": page[-1][0] if len(rows) > limit else None}
    finally:
        connection.close()
