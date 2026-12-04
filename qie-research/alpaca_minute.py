#!/usr/bin/env python3
"""Allowlisted Alpaca IEX one-minute historical fetch for stream gap repair."""

import datetime
import hashlib
import json
import urllib.parse


class MinuteRepairError(RuntimeError):
    pass


def _iso(value):
    return value.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def inspect_gap(symbol, first_minute, last_minute, credentials, sender, clock,
                protocol_module, fetch_module, timeout_seconds=15):
    symbol = str(symbol).strip().upper()
    if (not symbol or not symbol.replace(".", "").isalnum()
            or not isinstance(first_minute, int) or not isinstance(last_minute, int)
            or first_minute > last_minute or last_minute - first_minute >= 30):
        raise MinuteRepairError("minute repair request is invalid")
    start = datetime.datetime.fromtimestamp(first_minute * 60, datetime.timezone.utc)
    end = datetime.datetime.fromtimestamp(last_minute * 60, datetime.timezone.utc)
    query = urllib.parse.urlencode({
        "timeframe": "1Min", "start": _iso(start), "end": _iso(end),
        "feed": "iex", "adjustment": "raw", "sort": "asc", "limit": "1000",
    })
    url = "https://data.alpaca.markets/v2/stocks/%s/bars?%s" % (symbol, query)
    headers = credentials.headers()
    headers.update({"Accept": "application/json", "User-Agent": "QIE-stream-repair/1"})
    response = sender("GET", url, headers, None, timeout_seconds)
    if (not isinstance(response, fetch_module.HttpResponse)
            or response.status_code != 200 or not isinstance(response.body, bytes)
            or len(response.body) > 1_000_000):
        raise MinuteRepairError("minute repair did not return HTTP 200")
    try:
        payload = json.loads(response.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MinuteRepairError("minute repair response is invalid JSON") from exc
    if (not isinstance(payload, dict) or "bars" not in payload
            or (payload["bars"] is not None and not isinstance(payload["bars"], list))
            or payload.get("next_page_token") not in {None, ""}):
        raise MinuteRepairError("minute repair response shape is invalid")
    bars = []
    for row in payload.get("bars") or []:
        frame = json.dumps([{**row, "T": "b", "S": symbol}])
        unused_controls, parsed = protocol_module.parse_market_frame(frame)
        bars.extend(parsed)
    expected = list(range(first_minute, last_minute + 1))
    observed = [int(item.timestamp.timestamp() // 60) for item in bars]
    if any(value not in expected for value in observed) or observed != sorted(set(observed)):
        raise MinuteRepairError("minute repair response contains unexpected bars")
    observed_at = clock()
    if (not isinstance(observed_at, datetime.datetime) or observed_at.tzinfo is None
            or observed_at.utcoffset() is None):
        raise MinuteRepairError("minute repair clock is invalid")
    status = ("EXACT" if observed == expected else
              "NO_IEX_BAR_RETURNED" if not observed else "INCOMPLETE_IEX_BARS")
    return {"scope": "IEX_HISTORICAL_GET_ONLY", "symbol": symbol,
            "first_minute": first_minute, "last_minute": last_minute,
            "observed_minutes": observed,
            "missing_minutes": sorted(set(expected) - set(observed)),
            "response_hash": hashlib.sha256(response.body).hexdigest(),
            "observed_at": observed_at.astimezone(datetime.timezone.utc).isoformat(),
            "status": status, "bars": tuple(bars)}


def probe_gap(symbol, first_minute, last_minute, credentials, sender, clock,
              protocol_module, fetch_module, timeout_seconds=15):
    """Record what IEX returned without closing a transport gap or inventing a bar."""
    result = inspect_gap(symbol, first_minute, last_minute, credentials, sender,
                         clock, protocol_module, fetch_module, timeout_seconds)
    return {key: value for key, value in result.items() if key != "bars"}


def fetch_gap(symbol, first_minute, last_minute, credentials, sender, clock,
              protocol_module, fetch_module, timeout_seconds=15):
    result = inspect_gap(symbol, first_minute, last_minute, credentials, sender,
                         clock, protocol_module, fetch_module, timeout_seconds)
    if result["status"] != "EXACT":
        # A zero-bar IEX response is not proof that no market trade occurred.
        raise MinuteRepairError(result["status"])
    return result["bars"]
