#!/usr/bin/env python3
"""Allowlisted Alpaca paper HTTP client with an injectable transport."""

import hashlib
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import NamedTuple


class AlpacaClientError(RuntimeError):
    pass


class AmbiguousSubmitError(AlpacaClientError):
    pass


class DefinitiveRejectError(AlpacaClientError):
    def __init__(self, status_code, error_code):
        super().__init__("paper order was definitively rejected")
        self.status_code = status_code
        self.error_code = error_code


class PaperRequest(NamedTuple):
    method: str
    path: str
    query: tuple
    body: object
    operation: str


class HttpResponse(NamedTuple):
    status_code: int
    body: bytes
    headers: dict


class ParsedResponse(NamedTuple):
    status_code: int
    payload: object
    response_hash: str


def order_submit_request(payload):
    if not isinstance(payload, dict):
        raise AlpacaClientError("order payload must be an object")
    return PaperRequest("POST", "/v2/orders", (), payload, "SUBMIT_ORDER")


def order_by_client_id_request(client_order_id):
    if not isinstance(client_order_id, str) or not re.fullmatch(r"qie-[0-9a-f]{28}", client_order_id):
        raise AlpacaClientError("client order ID is invalid")
    return PaperRequest(
        "GET", "/v2/orders:by_client_order_id",
        (("client_order_id", client_order_id),), None, "GET_ORDER_BY_CLIENT_ID",
    )


def order_by_id_request(order_id):
    if not isinstance(order_id, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,128}", order_id):
        raise AlpacaClientError("broker order ID is invalid")
    return PaperRequest(
        "GET", "/v2/orders/" + order_id, (("nested", "true"),),
        None, "GET_ORDER_BY_ID",
    )


def account_request():
    return PaperRequest("GET", "/v2/account", (), None, "GET_ACCOUNT")


def clock_request():
    return PaperRequest("GET", "/v2/clock", (), None, "GET_CLOCK")


def calendar_request(start, end):
    if (not isinstance(start, str) or not isinstance(end, str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end)
            or start > end):
        raise AlpacaClientError("calendar date range is invalid")
    return PaperRequest(
        "GET", "/v2/calendar", (("start", start), ("end", end)),
        None, "GET_CALENDAR",
    )


def directory_request(status):
    if status not in ("active", "inactive"):
        raise AlpacaClientError("explicit listing status required")
    return PaperRequest("GET", "/v2/assets", (("asset_class", "us_equity"),
                                              ("status", status)), None, "GET_DIRECTORY")


def asset_request(symbol):
    symbol = str(symbol).strip().upper()
    if not symbol or not symbol.replace(".", "").isalnum():
        raise AlpacaClientError("asset symbol is invalid")
    return PaperRequest("GET", "/v2/assets/" + symbol, (), None, "GET_ASSET")


def orders_request():
    return PaperRequest("GET", "/v2/orders", (("status", "open"), ("nested", "true")), None, "GET_ORDERS")


def positions_request():
    return PaperRequest("GET", "/v2/positions", (), None, "GET_POSITIONS")


def cancel_order_request(order_id):
    if not isinstance(order_id, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,128}", order_id):
        raise AlpacaClientError("broker order ID is invalid")
    return PaperRequest("DELETE", "/v2/orders/" + order_id, (), None, "CANCEL_ORDER")


def _validate_request(request):
    if not isinstance(request, PaperRequest):
        raise AlpacaClientError("paper request is invalid")
    allowed = {
        ("POST", "/v2/orders", "SUBMIT_ORDER"),
        ("GET", "/v2/orders:by_client_order_id", "GET_ORDER_BY_CLIENT_ID"),
        ("GET", "/v2/account", "GET_ACCOUNT"),
        ("GET", "/v2/clock", "GET_CLOCK"),
        ("GET", "/v2/calendar", "GET_CALENDAR"),
        ("GET", "/v2/assets", "GET_DIRECTORY"),
        ("GET", "/v2/orders", "GET_ORDERS"),
        ("GET", "/v2/positions", "GET_POSITIONS"),
    }
    identity = (request.method, request.path, request.operation)
    dynamic_asset = (request.method == "GET" and request.operation == "GET_ASSET"
                     and re.fullmatch(r"/v2/assets/[A-Z0-9.]+", request.path))
    dynamic_cancel = (request.method == "DELETE" and request.operation == "CANCEL_ORDER"
                      and re.fullmatch(r"/v2/orders/[A-Za-z0-9-]{8,128}", request.path))
    dynamic_order = (request.method == "GET" and request.operation == "GET_ORDER_BY_ID"
                     and re.fullmatch(r"/v2/orders/[A-Za-z0-9-]{8,128}", request.path))
    if identity not in allowed and not dynamic_asset and not dynamic_cancel and not dynamic_order:
        raise AlpacaClientError("paper request route is not allowlisted")
    if request.method == "POST" and not isinstance(request.body, dict):
        raise AlpacaClientError("POST request body is missing")
    if request.method != "POST" and request.body is not None:
        raise AlpacaClientError("non-POST request contains a body")
    expected_queries = {
        "GET_DIRECTORY": {"asset_class", "status"},
        "GET_ORDER_BY_CLIENT_ID": {"client_order_id"},
        "GET_ORDERS": {"status", "nested"},
        "GET_ORDER_BY_ID": {"nested"},
        "GET_CALENDAR": {"start", "end"},
    }
    query_keys = {key for key, unused_value in request.query}
    if query_keys != expected_queries.get(request.operation, set()):
        raise AlpacaClientError("paper request query is not allowlisted")
    if request.operation == "GET_DIRECTORY" and request != directory_request(dict(request.query)["status"]):
        raise AlpacaClientError("invalid listing query")
    return True


def request_url(config, request):
    _validate_request(request)
    base = config.trading_base_url.rstrip("/")
    query = urllib.parse.urlencode(request.query)
    return base + request.path + (("?" + query) if query else "")


def execute(config, credentials, request, sender, timeout_seconds=10):
    validate = getattr(config, "trading_base_url", None)
    if validate != "https://paper-api.alpaca.markets":
        raise AlpacaClientError("only the Alpaca paper endpoint is allowed")
    if (getattr(config, "network_enabled", None) is not True
            or getattr(config, "live_trading_forbidden", None) is not True
            or getattr(config, "mode", None) not in {"RESEARCH_ONLY", "PAPER"}):
        raise AlpacaClientError("paper network read gates are not satisfied")
    mutating = request.method in {"POST", "DELETE"}
    if mutating and (getattr(config, "mode", None) != "PAPER"
                     or getattr(config, "owner_paper_authorized", None) is not True):
        raise AlpacaClientError("paper network execution gates are not satisfied")
    if not callable(sender) or not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
        raise AlpacaClientError("HTTP sender or timeout is invalid")
    url = request_url(config, request)
    headers = credentials.headers()
    if (set(headers) != {"APCA-API-KEY-ID", "APCA-API-SECRET-KEY"}
            or not all(isinstance(value, str) and value for value in headers.values())):
        raise AlpacaClientError("Alpaca credentials object is invalid")
    headers.update({"Accept": "application/json", "User-Agent": "QIE-paper/1"})
    body = None
    if request.body is not None:
        body = json.dumps(request.body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    try:
        response = sender(request.method, url, headers, body, timeout_seconds)
    except (TimeoutError, socket.timeout, ConnectionError) as exc:
        if request.operation == "SUBMIT_ORDER":
            raise AmbiguousSubmitError("paper submit outcome is unknown") from exc
        raise AlpacaClientError("paper request transport failed") from exc
    if not isinstance(response, HttpResponse) or not isinstance(response.body, bytes):
        raise AlpacaClientError("HTTP sender returned an invalid response")
    try:
        payload = json.loads(response.body.decode("utf-8")) if response.body else None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AlpacaClientError("Alpaca response is not valid UTF-8 JSON") from exc
    if not 200 <= response.status_code < 300:
        code = payload.get("code") if isinstance(payload, dict) else "HTTP_%d" % response.status_code
        if request.operation == "SUBMIT_ORDER" and 400 <= response.status_code < 500:
            raise DefinitiveRejectError(response.status_code, str(code))
        raise AlpacaClientError("Alpaca paper request failed with HTTP %d" % response.status_code)
    return ParsedResponse(
        response.status_code, payload, hashlib.sha256(response.body).hexdigest(),
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def urllib_sender(method, url, headers, body, timeout_seconds):
    if method != "GET" or body is not None:
        raise AlpacaClientError("research transport permits GET only")
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            return HttpResponse(response.status, response.read(), dict(response.headers))
    except urllib.error.HTTPError as exc:
        return HttpResponse(exc.code, exc.read(), dict(exc.headers))
