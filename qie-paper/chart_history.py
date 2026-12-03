#!/usr/bin/env python3
"""Bounded GET-only IEX chart history, separate from certification datasets."""

import datetime
import hashlib
import json
import os
import tempfile
import time
import urllib.parse
from decimal import Decimal, InvalidOperation


SCHEMA = "qie.chart-history.v1"
SYMBOLS = ("SPY", "AAPL", "MSFT", "NVDA", "QQQ")
WINDOWS = {"5Min": 45, "1Day": 400}
MAX_PAGES = 10
MAX_PAGE_BYTES = 8_000_000
MAX_FILE_BYTES = 25_000_000


class ChartHistoryError(ValueError):
    pass


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None:
        raise ChartHistoryError("chart history clock is invalid")
    return value.astimezone(datetime.timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _hash(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _number(value, positive=True):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise ChartHistoryError("chart bar number is invalid") from exc
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise ChartHistoryError("chart bar number is invalid")
    return format(number, "f")


def _parse_bar(row, symbol, start, end):
    if not isinstance(row, dict) or not isinstance(row.get("t"), str):
        raise ChartHistoryError("chart bar shape is invalid")
    try:
        instant = datetime.datetime.fromisoformat(row["t"].replace("Z", "+00:00"))
        instant = _utc(instant)
    except ValueError as exc:
        raise ChartHistoryError("chart bar timestamp is invalid") from exc
    if not start <= instant <= end:
        raise ChartHistoryError("chart bar is outside the requested window")
    prices = tuple(_number(row.get(key)) for key in ("o", "h", "l", "c"))
    volume = _number(row.get("v"), positive=False)
    if Decimal(prices[1]) < max(map(Decimal, prices)) or Decimal(prices[2]) > min(map(Decimal, prices)):
        raise ChartHistoryError("chart bar geometry is invalid")
    return {"symbol": symbol, "timestamp": instant.isoformat(),
            "open": prices[0], "high": prices[1], "low": prices[2],
            "close": prices[3], "volume": volume}


def _request_url(symbols, timeframe, start, end, token):
    if timeframe not in WINDOWS or tuple(symbols) != SYMBOLS:
        raise ChartHistoryError("chart request policy is invalid")
    query = {"symbols": ",".join(symbols), "timeframe": timeframe,
             "start": start.isoformat(), "end": end.isoformat(),
             "limit": "10000", "adjustment": "raw", "feed": "iex", "sort": "asc"}
    if token is not None:
        query["page_token"] = token
    return "https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(query)


def fetch_series(symbols, timeframe, start, end, credentials, sender):
    """Follow every Alpaca page: its page limit is shared by all symbols."""
    start, end = _utc(start), _utc(end)
    headers = {**credentials.headers(), "Accept": "application/json",
               "User-Agent": "QIE-chart-history/1"}
    if set(headers) != {"APCA-API-KEY-ID", "APCA-API-SECRET-KEY", "Accept", "User-Agent"}:
        raise ChartHistoryError("chart credentials are invalid")
    bars = {symbol: [] for symbol in symbols}
    previous = {}
    hashes = []
    seen_tokens = set()
    token = None
    for unused_page in range(MAX_PAGES):
        response = sender("GET", _request_url(symbols, timeframe, start, end, token),
                          headers, None, 25)
        if (getattr(response, "status_code", None) != 200
                or not isinstance(getattr(response, "body", None), bytes)
                or len(response.body) > MAX_PAGE_BYTES):
            raise ChartHistoryError("chart history GET failed")
        hashes.append(hashlib.sha256(response.body).hexdigest())
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ChartHistoryError("chart history response is invalid") from exc
        if (not isinstance(payload, dict) or not isinstance(payload.get("bars"), dict)
                or set(payload["bars"]) - set(symbols)):
            raise ChartHistoryError("chart history symbols are invalid")
        for symbol, rows in payload["bars"].items():
            if not isinstance(rows, list):
                raise ChartHistoryError("chart history rows are invalid")
            for row in rows:
                bar = _parse_bar(row, symbol, start, end)
                if symbol in previous and bar["timestamp"] <= previous[symbol]:
                    raise ChartHistoryError("chart history is duplicated or reordered")
                previous[symbol] = bar["timestamp"]
                bars[symbol].append(bar)
        next_token = payload.get("next_page_token")
        if next_token is None:
            return {"start": start.isoformat(), "end": end.isoformat(),
                    "page_hashes": hashes, "bars": bars}
        if not isinstance(next_token, str) or not next_token or next_token in seen_tokens:
            raise ChartHistoryError("chart pagination token is invalid")
        seen_tokens.add(next_token)
        token = next_token
    raise ChartHistoryError("chart pagination exceeded the page limit")


def capture(credentials, sender, now):
    now = _utc(now)
    end_intraday = now - datetime.timedelta(minutes=20)
    end_daily = now.replace(hour=0, minute=0, second=0, microsecond=0) - datetime.timedelta(seconds=1)
    series = {}
    for timeframe, end in (("5Min", end_intraday), ("1Day", end_daily)):
        start = end - datetime.timedelta(days=WINDOWS[timeframe])
        series[timeframe] = fetch_series(SYMBOLS, timeframe, start, end,
                                         credentials, sender)
    document = {"schema_version": SCHEMA, "captured_at": now.isoformat(),
                "feed": "iex", "last_error_at": None, "series": series}
    document["content_hash"] = _hash(document)
    return document


def _write(path, document):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".chart-history-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(_canonical(document))
            target.flush()
            os.fsync(target.fileno())
        for attempt in range(6):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def publish(path, document):
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA
            or document.get("content_hash") != _hash({key: value for key, value in document.items()
                                                       if key != "content_hash"})):
        raise ChartHistoryError("chart cache document is invalid")
    _write(path, document)


def _read(path):
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            raise ChartHistoryError("chart cache exceeds the size limit")
        with open(path, "rb") as source:
            document = json.load(source)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChartHistoryError("chart cache is unreadable") from exc
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA
            or document.get("content_hash") != _hash({key: value for key, value in document.items()
                                                       if key != "content_hash"})):
        raise ChartHistoryError("chart cache integrity failed")
    return document


def record_failure(path, now):
    try:
        document = _read(path)
    except ChartHistoryError:
        document = None
    if document is None:
        return
    document["last_error_at"] = _utc(now).isoformat()
    document["content_hash"] = _hash({key: value for key, value in document.items()
                                      if key != "content_hash"})
    _write(path, document)


def project(path, symbol, timeframe):
    if symbol not in SYMBOLS or timeframe not in WINDOWS:
        raise ValueError("invalid chart request")
    document = _read(path)
    if document is None:
        return {"available": False, "symbol": symbol, "timeframe": timeframe,
                "bars": [], "captured_at": None, "last_error_at": None}
    series = document["series"][timeframe]
    bars = series["bars"][symbol]
    return {"available": True, "symbol": symbol, "timeframe": timeframe,
            "feed": document["feed"], "captured_at": document["captured_at"],
            "last_error_at": document["last_error_at"], "start": series["start"],
            "end": series["end"], "source_hash": document["content_hash"],
            "page_count": len(series["page_hashes"]), "bar_count": len(bars),
            "bars": bars}


def summary(path):
    document = _read(path)
    if document is None:
        return {"available": False, "feed": "iex", "captured_at": None,
                "items": []}
    series = document["series"]["5Min"]["bars"]
    return {"available": True, "feed": document["feed"],
            "captured_at": document["captured_at"],
            "last_error_at": document["last_error_at"],
            "items": [{"symbol": symbol, "bar_count": len(series[symbol]),
                       "last_bar": series[symbol][-1] if series[symbol] else None}
                      for symbol in SYMBOLS]}


def observe_forever(stop, path, secret_path, modules):
    while not stop.is_set():
        now = datetime.datetime.now(datetime.timezone.utc)
        try:
            credentials = modules["secret_store"].load(
                secret_path, modules["config"].Credentials)
            document = capture(credentials, modules["alpaca_fetch"].urllib_sender, now)
            publish(path, document)
            interval = 900
        except Exception:
            # Do not persist exception text: a transport could echo private data.
            try:
                record_failure(path, now)
            except OSError:
                # Preserve the last complete cache and try again next cycle.
                pass
            interval = 120
        stop.wait(interval)
