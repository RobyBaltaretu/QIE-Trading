"""Reconstruct IEX daily spreads from a verified, read-only quote ledger."""
from collections import Counter
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from statistics import median


def rebuild(runtime_root, sessions, modules, timestamp):
    store = modules["quote_store"]
    quotes = modules["quote_observation"]
    artifacts = modules["artifact_io"]
    path = (Path(runtime_root) / "quote-observations.sqlite3").resolve()
    samples = {(d, s): {} for d in sessions for s in store.SYMBOLS}
    rejected = {key: Counter() for key in samples}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        store.verify(db)
        for captured, raw, event in db.execute(
                "SELECT captured_at,document_json,event_hash FROM quote_observations ORDER BY sequence"):
            at = timestamp(captured)
            day = at.date().isoformat()
            if day not in sessions:
                continue
            opened, closed = sessions[day]
            if not opened <= at < closed:
                continue
            doc = json.loads(raw)
            if (doc["feed"] != "iex" or doc["scope"] != "IEX_ONLY_NOT_NBBO"
                    or tuple(i["symbol"] for i in doc["items"]) != store.SYMBOLS):
                raise ValueError("unexpected quote feed or universe")
            for item in doc["items"]:
                symbol = item["symbol"]
                key = day, symbol
                if item["status"] in ("NO_QUOTE", "INVALID_QUOTE"):
                    rejected[key][item["status"]] += 1
                    continue
                if item["status"] != "OBSERVED":
                    raise ValueError("unexpected quote status")
                when = timestamp(item["timestamp"])
                if not opened <= when <= at or (at-when).total_seconds() > store.FRESH_SECONDS:
                    rejected[key]["FUTURE" if when > at else "STALE"] += 1
                    continue
                checked = quotes._quote(symbol, dict(t=item["timestamp"], bp=item["bid"],
                    ap=item["ask"], bs=item["bid_size"], **{"as": item["ask_size"]}), at)
                if checked["spread_bps"] != item["spread_bps"] or checked["spread"] != item["spread"]:
                    raise ValueError("quote spread does not match bid/ask")
                spread = Decimal(checked["spread_bps"])
                if spread <= 0:
                    rejected[key]["ZERO_SPREAD"] += 1
                    continue
                seen = samples[key]
                if when in seen:
                    if seen[when][0] != checked:
                        raise ValueError("conflicting duplicate quote")
                    rejected[key]["DUPLICATE"] += 1
                    continue
                seen[when] = (checked, event, spread)
    results = {}
    for (day, symbol), seen in samples.items():
        events = [event for _, event, _ in seen.values()]
        basis = dict(session=day, symbol=symbol, feed="iex", events=events,
                     window=sessions[day], freshness_seconds=store.FRESH_SECONDS)
        results.setdefault(day, {})[symbol] = dict(
            spread_bps=str(median(x[2] for x in seen.values())) if seen else None,
            quote_hash=artifacts.digest(basis) if seen else None,
            distinct=len(events), excluded=sum(rejected[day, symbol].values()),
            reasons=dict(rejected[day, symbol]))
    return results
