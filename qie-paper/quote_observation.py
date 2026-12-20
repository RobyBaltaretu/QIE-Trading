#!/usr/bin/env python3
"""GET-only IEX quotes for display and execution-cost research, never an order gate."""

import datetime
import hashlib
import json
import os
import tempfile
import time
import urllib.parse
from decimal import Decimal, InvalidOperation


SCHEMA = "qie.quote-observation.v1"
SYMBOLS = ("SPY", "AAPL", "MSFT", "NVDA", "QQQ")
URL = "https://data.alpaca.markets/v2/stocks/quotes/latest"
MAX_RESPONSE_BYTES = 100_000
MAX_CACHE_BYTES = 20_000
FRESH_SECONDS = 30


class QuoteObservationError(ValueError):
    pass


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None:
        raise QuoteObservationError("quote clock is invalid")
    return value.astimezone(datetime.timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _hash(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _price(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise QuoteObservationError("quote price is invalid") from exc
    if not number.is_finite() or number <= 0:
        raise QuoteObservationError("quote price is invalid")
    return number


def _quote(symbol, row, now):
    if not isinstance(row, dict) or not isinstance(row.get("t"), str):
        raise QuoteObservationError("quote shape is invalid")
    try:
        timestamp = _utc(datetime.datetime.fromisoformat(
            row["t"].replace("Z", "+00:00")))
    except (TypeError, ValueError) as exc:
        raise QuoteObservationError("quote timestamp is invalid") from exc
    if timestamp > now + datetime.timedelta(seconds=5):
        raise QuoteObservationError("quote timestamp is in the future")
    bid, ask = _price(row.get("bp")), _price(row.get("ap"))
    if ask < bid:
        raise QuoteObservationError("quote market is crossed")
    try:
        bid_size, ask_size = int(row.get("bs")), int(row.get("as"))
    except (TypeError, ValueError) as exc:
        raise QuoteObservationError("quote size is invalid") from exc
    if (bid_size <= 0 or ask_size <= 0 or isinstance(row.get("bs"), bool)
            or isinstance(row.get("as"), bool)
            or str(row.get("bs")) != str(bid_size)
            or str(row.get("as")) != str(ask_size)):
        raise QuoteObservationError("quote size is invalid")
    midpoint = (bid + ask) / 2
    spread = ask - bid
    return {"symbol": symbol, "timestamp": timestamp.isoformat(),
            "bid": format(bid, "f"), "ask": format(ask, "f"),
            "bid_size": bid_size, "ask_size": ask_size,
            "spread": format(spread, "f"),
            "spread_bps": format(spread / midpoint * 10000, ".4f")}


def capture(credentials, sender, now, *, receipt_clock=None):
    now = _utc(now)
    headers = {**credentials.headers(), "Accept": "application/json",
               "User-Agent": "QIE-quote-observation/1"}
    if set(headers) != {"APCA-API-KEY-ID", "APCA-API-SECRET-KEY",
                        "Accept", "User-Agent"}:
        raise QuoteObservationError("quote credentials are invalid")
    url = URL + "?" + urllib.parse.urlencode({
        "symbols": ",".join(SYMBOLS), "feed": "iex"})
    response = sender("GET", url, headers, None, 15)
    requested_at = now
    if receipt_clock is not None:
        now = _utc(receipt_clock())
        if now < requested_at:
            raise QuoteObservationError("quote clock moved backwards")
    if (getattr(response, "status_code", None) != 200
            or not isinstance(getattr(response, "body", None), bytes)
            or len(response.body) > MAX_RESPONSE_BYTES):
        raise QuoteObservationError("quote GET failed")
    try:
        payload = json.loads(response.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise QuoteObservationError("quote response is invalid") from exc
    if (not isinstance(payload, dict) or not isinstance(payload.get("quotes"), dict)
            or set(payload["quotes"]) - set(SYMBOLS)):
        raise QuoteObservationError("quote symbols are invalid")
    items = []
    for symbol in SYMBOLS:
        row = payload["quotes"].get(symbol)
        if row is None:
            items.append({"symbol": symbol, "status": "NO_QUOTE"})
            continue
        try:
            items.append({**_quote(symbol, row, now), "status": "OBSERVED"})
        except QuoteObservationError:
            items.append({"symbol": symbol, "status": "INVALID_QUOTE"})
    document = {"schema_version": SCHEMA, "feed": "iex",
                "scope": "IEX_ONLY_NOT_NBBO", "captured_at": now.isoformat(),
                "requested_at": requested_at.isoformat(),
                "response_hash": hashlib.sha256(response.body).hexdigest(),
                "last_error_at": None, "items": items}
    document["content_hash"] = _hash(document)
    return document


def _write(path, document):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".quote-observation-", dir=directory)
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
            or document.get("content_hash") != _hash({
                key: value for key, value in document.items() if key != "content_hash"})):
        raise QuoteObservationError("quote document integrity failed")
    _write(path, document)


def _read(path):
    try:
        if os.path.getsize(path) > MAX_CACHE_BYTES:
            raise QuoteObservationError("quote cache exceeds the size limit")
        with open(path, "rb") as source:
            document = json.load(source)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise QuoteObservationError("quote cache is unreadable") from exc
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA
            or document.get("content_hash") != _hash({
                key: value for key, value in document.items() if key != "content_hash"})):
        raise QuoteObservationError("quote cache integrity failed")
    return document


def record_failure(path, now):
    try:
        document = _read(path)
    except QuoteObservationError:
        document = None
    if document is None:
        return
    document["last_error_at"] = _utc(now).isoformat()
    document["content_hash"] = _hash({
        key: value for key, value in document.items() if key != "content_hash"})
    _write(path, document)


def snapshot(path, now):
    now = _utc(now)
    document = _read(path)
    if document is None:
        return {"available": False, "feed": "iex", "scope": "IEX_ONLY_NOT_NBBO",
                "captured_at": None, "last_error_at": None, "items": []}
    items = []
    for item in document["items"]:
        if item["status"] != "OBSERVED":
            items.append(item)
            continue
        event_at = _utc(datetime.datetime.fromisoformat(item["timestamp"]))
        captured = _utc(datetime.datetime.fromisoformat(document["captured_at"]))
        age = (now - event_at).total_seconds()
        items.append({**item, "age_seconds": max(0, int(age)),
                      "fresh": event_at <= captured <= now and age <= FRESH_SECONDS})
    return {"available": True, "feed": document["feed"],
            "scope": document["scope"], "captured_at": document["captured_at"],
            "last_error_at": document["last_error_at"],
            "response_hash": document["response_hash"], "items": items}


def observe_forever(stop, path, secret_path, modules):
    store_path = os.path.join(os.path.dirname(path), "quote-observations.sqlite3")
    store = modules["quote_store"].connect(store_path)
    try:
        modules["quote_store"].verify(store)
        _observe_loop(stop, path, secret_path, modules, store)
    finally:
        store.close()


def _observe_loop(stop, path, secret_path, modules, store):
    while not stop.is_set():
        now = datetime.datetime.now(datetime.timezone.utc)
        try:
            credentials = modules["secret_store"].load(
                secret_path, modules["config"].Credentials)
            document = capture(credentials, modules["alpaca_fetch"].urllib_sender, now,
                               receipt_clock=lambda: datetime.datetime.now(datetime.timezone.utc))
            now = datetime.datetime.fromisoformat(document["captured_at"])
            modules["quote_store"].append(store, document)
            publish(path, document)
            interval = 15 if any(item["status"] == "OBSERVED" and
                                 (now - datetime.datetime.fromisoformat(
                                     item["timestamp"])).total_seconds() <= 60
                                 for item in document["items"]) else 120
        except Exception:
            # Never persist transport exceptions: they may include private headers.
            try:
                record_failure(path, now)
            except OSError:
                pass
            interval = 60
        stop.wait(interval)
