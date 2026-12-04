#!/usr/bin/env python3
"""Allowlisted Alpaca IEX one-minute historical fetch for stream gap repair."""

import datetime
import json
import urllib.parse


class MinuteRepairError(RuntimeError):
    pass


def _iso(value):
    return value.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def fetch_gap(symbol, first_minute, last_minute, credentials, sender, clock,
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
    if not isinstance(response, fetch_module.HttpResponse) or response.status_code != 200:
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
    if observed != expected:
        # A zero-bar IEX response is observable evidence of absence in that
        # response, not proof that no market trade occurred. Keep the gap open.
        reason = "NO_IEX_BAR_RETURNED" if not observed else "INCOMPLETE_IEX_BARS"
        raise MinuteRepairError(reason)
    observed_at = clock()
    if (not isinstance(observed_at, datetime.datetime) or observed_at.tzinfo is None
            or observed_at.utcoffset() is None):
        raise MinuteRepairError("minute repair clock is invalid")
    return tuple(bars)
