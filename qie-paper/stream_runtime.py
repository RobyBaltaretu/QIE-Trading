#!/usr/bin/env python3
"""Supervised Alpaca WebSocket connections with bounded retry and safe shutdown."""

import datetime
from typing import NamedTuple


class StreamRuntimeError(RuntimeError):
    pass


class MarketRun(NamedTuple):
    supervisor_state: object
    bars_processed: int


def _minute_sequence(timestamp):
    return int(timestamp.timestamp() // 60)


def run_market_connection(credentials, symbols, on_bar, stop_requested,
                          socket_factory, protocol_module, supervisor_module,
                          now_fn, on_state=None, on_gap=None, accept_bar=None):
    if not all(callable(item) for item in (on_bar, stop_requested, socket_factory, now_fn)):
        raise StreamRuntimeError("market stream callbacks are invalid")
    state = supervisor_module.begin_connect(supervisor_module.INITIAL_STATE, now_fn())
    sock = socket_factory(protocol_module.MARKET_URL)
    bars_processed = 0
    try:
        controls, bars = protocol_module.parse_market_frame(sock.recv())
        if bars:
            raise StreamRuntimeError("IEX sent data before authentication")
        protocol_module.validate_market_control(controls, "connected")
        sock.send(protocol_module.market_auth_frame(credentials))
        controls, bars = protocol_module.parse_market_frame(sock.recv())
        if bars:
            raise StreamRuntimeError("IEX sent data before authentication")
        protocol_module.validate_market_control(controls, "authenticated")
        state = supervisor_module.authenticated(state, now_fn())
        if on_state:
            on_state("MARKET_AUTHENTICATED", state)
        sock.send(protocol_module.market_subscribe_frame(symbols))
        controls, bars = protocol_module.parse_market_frame(sock.recv())
        if bars:
            raise StreamRuntimeError("IEX sent data before subscription acknowledgement")
        protocol_module.validate_market_control(controls, "subscription", symbols)
        state = supervisor_module.subscribed(state, symbols, now_fn())
        if on_state:
            on_state("MARKET_SUBSCRIBED", state)
        while not stop_requested():
            frame = (sock.recv_stream(stop_requested) if hasattr(sock, "recv_stream")
                     else sock.recv())
            if frame is None:
                continue
            controls, bars = protocol_module.parse_market_frame(frame)
            if controls:
                protocol_module.validate_market_control(controls, "subscription", symbols)
            for bar in bars:
                if accept_bar is not None and not accept_bar(bar):
                    continue
                state = supervisor_module.on_event(
                    state, bar.symbol, _minute_sequence(bar.timestamp), now_fn(),
                )
                if state.open_gaps:
                    if on_gap is None:
                        raise StreamRuntimeError("IEX minute gap requires historical repair")
                    if on_gap(bar, state.open_gaps) is True:
                        for symbol, first_sequence, last_sequence in state.open_gaps:
                            state = supervisor_module.close_gap(
                                state, symbol, first_sequence, last_sequence,
                            )
                else:
                    on_bar(bar)
                bars_processed += 1
        return MarketRun(state, bars_processed)
    finally:
        sock.close()


def run_trade_connection(credentials, on_update, stop_requested,
                         socket_factory, protocol_module, on_state=None):
    if not all(callable(item) for item in (on_update, stop_requested, socket_factory)):
        raise StreamRuntimeError("trade stream callbacks are invalid")
    sock = socket_factory(protocol_module.TRADING_URL)
    processed = 0
    try:
        sock.send(protocol_module.trading_auth_frame(credentials))
        if protocol_module.validate_trade_control_frame(sock.recv()) != "authorization":
            raise StreamRuntimeError("trade authorization acknowledgement is missing")
        if on_state:
            on_state("TRADE_AUTHENTICATED", None)
        sock.send(protocol_module.trade_updates_listen_frame())
        if protocol_module.validate_trade_control_frame(sock.recv()) != "listening":
            raise StreamRuntimeError("trade subscription acknowledgement is missing")
        if on_state:
            on_state("TRADE_LISTENING", None)
        while not stop_requested():
            if hasattr(sock, "recv_stream"):
                frame = sock.recv_stream(stop_requested)
                if frame is None:
                    continue
            else:
                frame = sock.recv()
            on_update(frame)
            processed += 1
        return processed
    finally:
        sock.close()


def supervise(connect_once, stop_requested, sleep, on_failure,
              maximum_failures=None):
    if not all(callable(item) for item in (connect_once, stop_requested, sleep, on_failure)):
        raise StreamRuntimeError("stream supervision callbacks are invalid")
    if maximum_failures is not None and (not isinstance(maximum_failures, int)
                                         or maximum_failures < 1):
        raise StreamRuntimeError("maximum failures is invalid")
    failures = 0
    while not stop_requested():
        try:
            connect_once()
            failures = 0
        except Exception as exc:
            if stop_requested():
                break
            failures += 1
            delay = min(60, 2 ** min(failures, 6))
            on_failure(exc, failures, delay)
            if maximum_failures is not None and failures >= maximum_failures:
                raise StreamRuntimeError("stream retry budget exhausted") from exc
            sleep(delay)
    return failures
