#!/usr/bin/env python3
"""Alpaca IEX and paper trade-update WebSocket protocol adapters."""

import datetime
import json
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


MARKET_URL = "wss://stream.data.alpaca.markets/v2/iex"
TRADING_URL = "wss://paper-api.alpaca.markets/stream"


class StreamProtocolError(ValueError):
    pass


class MinuteBar(NamedTuple):
    symbol: str
    timestamp: datetime.datetime
    open: str
    high: str
    low: str
    close: str
    volume: str
    trade_count: int
    vwap: str


def _credentials(credentials):
    headers = credentials.headers()
    if set(headers) != {"APCA-API-KEY-ID", "APCA-API-SECRET-KEY"}:
        raise StreamProtocolError("Alpaca credentials object is invalid")
    return headers["APCA-API-KEY-ID"], headers["APCA-API-SECRET-KEY"]


def market_auth_frame(credentials):
    key, secret = _credentials(credentials)
    return json.dumps({"action": "auth", "key": key, "secret": secret},
                      separators=(",", ":"))


def market_subscribe_frame(symbols):
    symbols = tuple(sorted(str(symbol).strip().upper() for symbol in symbols))
    if (not symbols or len(symbols) > 25 or len(set(symbols)) != len(symbols)
            or any(not symbol.replace(".", "").isalnum() for symbol in symbols)):
        raise StreamProtocolError("IEX subscription symbols are invalid")
    return json.dumps({"action": "subscribe", "bars": list(symbols)},
                      separators=(",", ":"))


def trading_auth_frame(credentials):
    key, secret = _credentials(credentials)
    return json.dumps({"action": "auth", "key": key, "secret": secret},
                      separators=(",", ":"))


def trade_updates_listen_frame():
    return json.dumps({"action": "listen", "data": {"streams": ["trade_updates"]}},
                      separators=(",", ":"))


def _decode(raw):
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise StreamProtocolError("WebSocket frame is not UTF-8 JSON") from exc
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise StreamProtocolError("WebSocket frame is not JSON") from exc


def parse_market_frame(raw):
    payload = _decode(raw)
    if not isinstance(payload, list) or not payload:
        raise StreamProtocolError("IEX frame must be a non-empty array")
    controls, bars = [], []
    for item in payload:
        if not isinstance(item, dict) or not isinstance(item.get("T"), str):
            raise StreamProtocolError("IEX message is invalid")
        if item["T"] in {"success", "error", "subscription"}:
            controls.append(item)
        elif item["T"] == "b":
            bars.append(_parse_bar(item))
        else:
            raise StreamProtocolError("unexpected IEX message type")
    return tuple(controls), tuple(bars)


def validate_market_control(controls, expected, symbols=()):
    if not isinstance(controls, tuple) or len(controls) != 1:
        raise StreamProtocolError("IEX control acknowledgement is invalid")
    item = controls[0]
    if expected == "connected":
        valid = item.get("T") == "success" and item.get("msg") == "connected"
    elif expected == "authenticated":
        valid = item.get("T") == "success" and item.get("msg") == "authenticated"
    elif expected == "subscription":
        wanted = sorted(str(symbol).strip().upper() for symbol in symbols)
        valid = (item.get("T") == "subscription"
                 and sorted(item.get("bars", [])) == wanted)
    else:
        raise StreamProtocolError("unknown IEX control acknowledgement")
    if not valid:
        raise StreamProtocolError("IEX %s acknowledgement failed" % expected)
    return expected


def _decimal(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise StreamProtocolError("IEX bar numeric field is invalid") from exc
    if not result.is_finite() or result < 0:
        raise StreamProtocolError("IEX bar numeric field is invalid")
    return format(result, "f")


def _parse_bar(item):
    try:
        timestamp = datetime.datetime.fromisoformat(str(item["t"]).replace("Z", "+00:00"))
    except (KeyError, ValueError) as exc:
        raise StreamProtocolError("IEX bar timestamp is invalid") from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise StreamProtocolError("IEX bar timestamp is invalid")
    symbol = str(item.get("S", "")).strip().upper()
    trade_count = item.get("n")
    values = tuple(_decimal(item.get(key)) for key in ("o", "h", "l", "c", "v", "vw"))
    if (not symbol or not symbol.replace(".", "").isalnum()
            or not isinstance(trade_count, int) or isinstance(trade_count, bool)
            or trade_count < 0
            or Decimal(values[1]) < max(Decimal(value) for value in values[:4])
            or Decimal(values[2]) > min(Decimal(value) for value in values[:4])):
        raise StreamProtocolError("IEX bar is invalid")
    return MinuteBar(symbol, timestamp.astimezone(datetime.timezone.utc),
                     *values[:4], values[4], trade_count, values[5])


def validate_trade_control_frame(raw):
    payload = _decode(raw)
    if not isinstance(payload, dict) or payload.get("stream") not in {"authorization", "listening"}:
        raise StreamProtocolError("unexpected trading control frame")
    data = payload.get("data")
    if payload["stream"] == "authorization":
        if not isinstance(data, dict) or data.get("status") != "authorized":
            raise StreamProtocolError("paper trading stream authorization failed")
    elif (not isinstance(data, dict)
          or data.get("streams") != ["trade_updates"]):
        raise StreamProtocolError("trade_updates subscription was not acknowledged")
    return payload["stream"]


class _HeartbeatSocket:
    def __init__(self, socket, websocket):
        self._socket = socket
        self._ws = websocket

    def __getattr__(self, name):
        return getattr(self._socket, name)

    def recv_stream(self, stop_requested):
        awaiting_pong = False
        while not stop_requested():
            try:
                opcode, frame = self._socket.recv_data_frame(control_frame=True)
            except self._ws.WebSocketTimeoutException:
                if stop_requested():
                    return None
                if awaiting_pong:
                    raise StreamProtocolError("WebSocket heartbeat timed out")
                self._socket.ping(b"qie")
                awaiting_pong = True
                continue
            if opcode in {self._ws.ABNF.OPCODE_TEXT, self._ws.ABNF.OPCODE_BINARY}:
                return frame.data
            if opcode == self._ws.ABNF.OPCODE_CLOSE:
                raise StreamProtocolError("WebSocket closed")
            if opcode == self._ws.ABNF.OPCODE_PONG and frame.data == b"qie":
                awaiting_pong = False
        return None


def open_socket(url, timeout_seconds=10):
    if url not in {MARKET_URL, TRADING_URL}:
        raise StreamProtocolError("WebSocket URL is outside the allowlist")
    try:
        import websocket
    except ImportError as exc:
        raise StreamProtocolError(
            "websocket-client is required for real Alpaca streams"
        ) from exc
    socket = websocket.create_connection(url, timeout=timeout_seconds, redirect_limit=0)
    return _HeartbeatSocket(socket, websocket)
