#!/usr/bin/env python3
"""Fail-closed paginated retrieval for the QIE Alpaca IEX adapter."""

import datetime
import hashlib
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import NamedTuple


class FetchError(RuntimeError):
    pass


class HttpResponse(NamedTuple):
    status_code: int
    body: bytes


class FetchedPage(NamedTuple):
    request_url: str
    request_hash: str
    response_hash: str
    retrieved_at: datetime.datetime
    raw_body: bytes
    parsed_page: object


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def fetch_all(initial_request, credentials, sender, clock, adapter_module,
              timeout_seconds=15, maximum_pages=1000):
    if (not callable(sender) or not callable(clock)
            or not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0
            or not isinstance(maximum_pages, int) or isinstance(maximum_pages, bool)
            or maximum_pages < 1):
        raise FetchError("historical fetch controls are invalid")
    headers = credentials.headers()
    if (set(headers) != {"APCA-API-KEY-ID", "APCA-API-SECRET-KEY"}
            or not all(isinstance(value, str) and value for value in headers.values())):
        raise FetchError("Alpaca credentials object is invalid")
    headers = {**headers, "Accept": "application/json", "User-Agent": "QIE-research/1"}
    request = initial_request
    pages = []
    seen_tokens = set()
    for unused_index in range(maximum_pages):
        url = (adapter_module.request_url(request, now=clock()) if request.timeframe == "1Min"
               else adapter_module.request_url(request))
        parsed_url = urllib.parse.urlparse(url)
        if (parsed_url.scheme != "https" or parsed_url.hostname != "data.alpaca.markets"
                or parsed_url.port is not None):
            raise FetchError("historical endpoint is outside the allowlist")
        try:
            response = sender("GET", url, headers, None, timeout_seconds)
        except (TimeoutError, socket.timeout, ConnectionError) as exc:
            raise FetchError("historical fetch transport failed") from exc
        if (not isinstance(response, HttpResponse) or not isinstance(response.body, bytes)
                or response.status_code != 200):
            raise FetchError("historical fetch did not return HTTP 200 bytes")
        retrieved_at = _utc(clock())
        if retrieved_at is None:
            raise FetchError("historical retrieval clock is invalid")
        parsed_page = adapter_module.parse_bars_page(
            response.body, request, retrieved_at,
        )
        pages.append(FetchedPage(
            url, parsed_page.request_hash, parsed_page.response_hash,
            retrieved_at, response.body, parsed_page,
        ))
        token = parsed_page.next_page_token
        if token is None:
            return tuple(pages)
        if token in seen_tokens:
            raise FetchError("historical pagination token was repeated")
        seen_tokens.add(token)
        request = request._replace(page_token=token)
    raise FetchError("historical pagination exceeded the page limit")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def urllib_sender(method, url, headers, body, timeout_seconds):
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            return HttpResponse(response.status, response.read())
    except urllib.error.HTTPError as exc:
        return HttpResponse(exc.code, exc.read())
