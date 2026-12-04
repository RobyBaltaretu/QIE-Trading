#!/usr/bin/env python3
"""GET-only repair of persisted IEX minute gaps; exact coverage is required."""

import datetime
import os


class GapRecoveryError(RuntimeError):
    pass


def recover(runtime_root, credentials, modules, sender=None, now_fn=None, limit=100):
    path = os.path.join(runtime_root, "stream-health.sqlite3")
    if not os.path.isfile(path):
        raise GapRecoveryError("stream health ledger does not exist")
    sender = sender or modules["alpaca_fetch"].urllib_sender
    now_fn = now_fn or (lambda: datetime.datetime.now(datetime.timezone.utc))
    health = modules["stream_health"]
    connection = health.connect(path)
    repaired = []
    partially_repaired = []
    deferred = []
    try:
        health.verify(connection)
        pending = health.all_open_gaps(connection, limit)
        for gap in pending:
            bars = []
            missing = []
            try:
                for first in range(gap.first_minute, gap.last_minute + 1, 30):
                    result = modules["alpaca_minute"].inspect_gap(
                        gap.symbol, first, min(first + 29, gap.last_minute),
                        credentials, sender, now_fn, modules["alpaca_stream"],
                        modules["alpaca_fetch"],
                    )
                    bars.extend(result["bars"])
                    missing.extend(result["missing_minutes"])
            except modules["alpaca_minute"].MinuteRepairError as exc:
                deferred.append({"symbol": gap.symbol, "first_minute": gap.first_minute,
                                 "last_minute": gap.last_minute, "reason": str(exc)})
                continue
            if not missing:
                health.repair_gap(connection, gap, bars, now_fn())
                repaired.append({"symbol": gap.symbol, "first_minute": gap.first_minute,
                                 "last_minute": gap.last_minute, "bars": len(bars)})
            elif bars:
                remaining = health.repair_partial_gap(connection, gap, bars, now_fn())
                partially_repaired.append({"symbol": gap.symbol,
                                           "first_minute": gap.first_minute,
                                           "last_minute": gap.last_minute,
                                           "bars": len(bars),
                                           "remaining": [child._asdict()
                                                         for child in remaining]})
            else:
                deferred.append({"symbol": gap.symbol, "first_minute": gap.first_minute,
                                 "last_minute": gap.last_minute,
                                 "reason": "NO_IEX_BAR_RETURNED"})
        head, event_count = health.verify(connection)
        remaining = connection.execute(
            "SELECT COUNT(*) FROM stream_gaps WHERE status='OPEN'",
        ).fetchone()[0]
        return {"scope": "GET_ONLY_IEX", "attempted": len(pending),
                "repaired": repaired, "partially_repaired": partially_repaired,
                "deferred": deferred,
                "remaining_open": remaining, "ledger_head": head,
                "event_count": event_count}
    finally:
        connection.close()
