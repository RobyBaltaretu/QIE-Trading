#!/usr/bin/env python3
"""Pure Alpaca historical request and response contracts for QIE."""

import datetime
import hashlib
import json
import urllib.parse
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


DATA_BASE_URL = "https://data.alpaca.markets"
HISTORICAL_PATH = "/v2/stocks/bars"
ADAPTER_VERSION = "qie.alpaca-iex-history.v1"


class AlpacaAdapterError(ValueError):
    pass


class HistoricalBarsRequest(NamedTuple):
    symbols: tuple
    start: datetime.datetime
    end: datetime.datetime
    timeframe: str
    feed: str
    adjustment: str
    sort: str
    limit: int
    page_token: object


class RawAlpacaBar(NamedTuple):
    symbol: str
    timestamp: datetime.datetime
    open: str
    high: str
    low: str
    close: str
    volume: str
    trade_count: int
    vwap: str


class ParsedBarsPage(NamedTuple):
    adapter_version: str
    request_hash: str
    retrieved_at: datetime.datetime
    response_hash: str
    bars: tuple
    next_page_token: object


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _iso(value):
    return _utc(value).isoformat().replace("+00:00", "Z")


def _decimal(value, name, allow_zero=False):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise AlpacaAdapterError("%s is invalid" % name) from exc
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0):
        raise AlpacaAdapterError("%s is not positive and finite" % name)
    return result


def _hash(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
        default=lambda item: item.isoformat() if isinstance(item, datetime.datetime) else list(item),
    ).encode("utf-8")).hexdigest()


def build_historical_request(symbols, start, end, page_token=None, limit=10000):
    symbols = tuple(str(symbol).strip().upper() for symbol in symbols)
    start, end = _utc(start), _utc(end)
    if (not symbols or len(symbols) > 25 or len(set(symbols)) != len(symbols)
            or any(not symbol or not symbol.replace(".", "").isalnum() for symbol in symbols)
            or start is None or end is None or start >= end
            or not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 10000
            or (page_token is not None and not str(page_token).strip())):
        raise AlpacaAdapterError("historical bars request is invalid")
    return HistoricalBarsRequest(
        symbols, start, end, "5Min", "iex", "raw", "asc", limit,
        None if page_token is None else str(page_token),
    )


def minute_history(symbols, start, end, feed, now, page_token=None, limit=10000):
    """Inclusive raw minute starts. No automatic ticker remapping."""
    request = build_historical_request(symbols, start, end, page_token, limit)
    clock = _utc(now)
    if (feed not in ("iex", "sip") or clock is None
            or request.end > clock - datetime.timedelta(minutes=16)
            or any(t.second or t.microsecond for t in (request.start, request.end))):
        raise AlpacaAdapterError("minute history requires delayed aligned endpoints")
    return request._replace(timeframe="1Min", feed=feed)


def request_url(request, *, now=None):
    if not isinstance(request, HistoricalBarsRequest):
        raise AlpacaAdapterError("unsupported historical request")
    validated = build_historical_request(
        request.symbols, request.start, request.end, request.page_token, request.limit,
    )
    if request.timeframe == "1Min":
        validated = minute_history(request.symbols, request.start, request.end,
                                   request.feed, now, request.page_token, request.limit)
    if validated != request:
        raise AlpacaAdapterError("historical request policy was altered")
    query = {
        "symbols": ",".join(request.symbols),
        "timeframe": request.timeframe,
        "start": _iso(request.start),
        "end": _iso(request.end),
        "limit": str(request.limit),
        "adjustment": request.adjustment,
        "feed": request.feed,
        "sort": request.sort,
    }
    if request.timeframe == "1Min":
        query["asof"] = "-"
    if request.page_token is not None:
        query["page_token"] = request.page_token
    return DATA_BASE_URL + HISTORICAL_PATH + "?" + urllib.parse.urlencode(query)


def parse_request_url(url, *, now=None):
    try:
        parsed = urllib.parse.urlparse(url)
        query = urllib.parse.parse_qs(parsed.query, strict_parsing=True)
    except ValueError as exc:
        raise AlpacaAdapterError("historical request URL is invalid") from exc
    allowed = {"symbols", "timeframe", "start", "end", "limit",
               "adjustment", "feed", "sort", "page_token"}
    minute = query.get("timeframe") == ["1Min"]
    if minute:
        allowed.add("asof")
    if (parsed.scheme != "https" or parsed.hostname != "data.alpaca.markets"
            or parsed.port is not None or parsed.path != HISTORICAL_PATH
            or set(query) - allowed or any(len(values) != 1 for values in query.values())):
        raise AlpacaAdapterError("historical request URL is outside the contract")
    required = allowed - {"page_token"}
    if set(query) - {"page_token"} != required:
        raise AlpacaAdapterError("historical request URL fields are incomplete")
    if ((not minute and (query["timeframe"][0] != "5Min" or query["feed"][0] != "iex"))
            or query["adjustment"][0] != "raw" or query["sort"][0] != "asc"):
        raise AlpacaAdapterError("historical request URL policy was altered")
    try:
        start = datetime.datetime.fromisoformat(query["start"][0].replace("Z", "+00:00"))
        end = datetime.datetime.fromisoformat(query["end"][0].replace("Z", "+00:00"))
        limit = int(query["limit"][0])
    except (ValueError, KeyError) as exc:
        raise AlpacaAdapterError("historical request URL values are invalid") from exc
    request = build_historical_request(
        tuple(query["symbols"][0].split(",")), start, end,
        query.get("page_token", [None])[0], limit,
    )
    if minute:
        request = minute_history(request.symbols, start, end, query["feed"][0], now,
                                 request.page_token, limit)
    if request_url(request, now=now) != url:
        raise AlpacaAdapterError("historical request URL is not canonical")
    return request


def request_fingerprint(request, *, now=None):
    return hashlib.sha256(request_url(request, now=now).encode("utf-8")).hexdigest()


def _parse_timestamp(value):
    if not isinstance(value, str):
        raise AlpacaAdapterError("bar timestamp is invalid")
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AlpacaAdapterError("bar timestamp is invalid") from exc
    parsed = _utc(parsed)
    if parsed is None:
        raise AlpacaAdapterError("bar timestamp is not timezone-aware")
    return parsed


def parse_bars_page(raw_body, request, retrieved_at):
    if not isinstance(raw_body, (bytes, bytearray)):
        raise AlpacaAdapterError("raw response must be bytes")
    retrieved_at = _utc(retrieved_at)
    if retrieved_at is None:
        raise AlpacaAdapterError("retrieval timestamp is invalid")
    request_url(request, now=retrieved_at)
    try:
        payload = json.loads(bytes(raw_body).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AlpacaAdapterError("Alpaca response is not valid UTF-8 JSON") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("bars"), dict):
        raise AlpacaAdapterError("Alpaca response bars object is missing")
    unexpected = set(payload["bars"]) - set(request.symbols)
    if unexpected:
        raise AlpacaAdapterError("Alpaca response contains an unrequested symbol")
    rows = []
    for symbol in request.symbols:
        symbol_rows = payload["bars"].get(symbol, [])
        if not isinstance(symbol_rows, list):
            raise AlpacaAdapterError("Alpaca symbol bars are invalid")
        previous = None
        for item in symbol_rows:
            if not isinstance(item, dict):
                raise AlpacaAdapterError("Alpaca bar is invalid")
            timestamp = _parse_timestamp(item.get("t"))
            if request.timeframe == "1Min" and (
                    not request.start <= timestamp <= request.end or timestamp.second or timestamp.microsecond):
                raise AlpacaAdapterError("minute outside requested window")
            if timestamp >= retrieved_at or (previous is not None and timestamp <= previous):
                raise AlpacaAdapterError("Alpaca bars are future, duplicate or reordered")
            prices = tuple(_decimal(item.get(key), key) for key in ("o", "h", "l", "c"))
            volume = _decimal(item.get("v"), "volume", allow_zero=True)
            vwap = _decimal(item.get("vw"), "vwap")
            trade_count = item.get("n")
            if (prices[1] < max(prices) or prices[2] > min(prices)
                    or not isinstance(trade_count, int) or isinstance(trade_count, bool)
                    or trade_count < 0):
                raise AlpacaAdapterError("Alpaca bar geometry is invalid")
            rows.append(RawAlpacaBar(
                symbol, timestamp, *(format(value, "f") for value in prices),
                format(volume, "f"), trade_count, format(vwap, "f"),
            ))
            previous = timestamp
    token = payload.get("next_page_token")
    if token is not None and (not isinstance(token, str) or not token.strip()):
        raise AlpacaAdapterError("next page token is invalid")
    return ParsedBarsPage(
        ("qie.alpaca-%s-minute.v2" % request.feed if request.timeframe == "1Min" else ADAPTER_VERSION),
        request_fingerprint(request, now=retrieved_at), retrieved_at,
        hashlib.sha256(bytes(raw_body)).hexdigest(), tuple(rows), token,
    )
