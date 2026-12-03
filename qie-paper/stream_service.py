#!/usr/bin/env python3
"""Concurrent authenticated Alpaca market/trade stream service for paper."""

import datetime
import os
import threading
import time


class StreamServiceError(RuntimeError):
    pass


def run(credentials, symbols, runtime_root, duration_seconds, modules,
        session_open, session_close, socket_factory=None, sleep=None, now_fn=None,
        historical_sender=None, external_stop=None):
    if (not isinstance(duration_seconds, (int, float)) or duration_seconds <= 0
            or duration_seconds > 86400):
        raise StreamServiceError("stream observation duration is invalid")
    now_fn = now_fn or (lambda: datetime.datetime.now(datetime.timezone.utc))
    started_at = now_fn()
    if not session_open <= started_at < session_close:
        raise StreamServiceError("stream observation requires a verified open regular session")
    symbols = tuple(sorted(str(symbol).strip().upper() for symbol in symbols))
    modules["alpaca_stream"].market_subscribe_frame(symbols)
    socket_factory = socket_factory or modules["alpaca_stream"].open_socket
    historical_sender = historical_sender or modules["alpaca_fetch"].urllib_sender
    os.makedirs(runtime_root, exist_ok=True)
    health_path = os.path.join(runtime_root, "stream-health.sqlite3")
    initial = modules["stream_health"].connect(health_path)
    initial.close()
    stop = threading.Event()
    sleep = sleep or stop.wait
    fatal_errors = []
    pending_bars = {}

    def health_call(function, *args):
        connection = modules["stream_health"].connect(health_path)
        try:
            return function(connection, *args)
        finally:
            connection.close()

    def on_state(event_type, unused_state):
        health_call(modules["stream_health"].record_component,
                    event_type, now_fn(),
                    {"symbols": symbols} if event_type == "MARKET_SUBSCRIBED" else {})

    def persist_bar(bar, received_at):
        gaps = health_call(modules["stream_health"].record_bar, bar, received_at)
        for gap in gaps:
            if gap.symbol != bar.symbol:
                continue
            repaired = []
            try:
                for first in range(gap.first_minute, gap.last_minute + 1, 30):
                    repaired.extend(modules["alpaca_minute"].fetch_gap(
                        gap.symbol, first, min(first + 29, gap.last_minute), credentials,
                        historical_sender, now_fn, modules["alpaca_stream"],
                        modules["alpaca_fetch"],
                    ))
            except modules["alpaca_minute"].MinuteRepairError:
                # The historical endpoint may lag a live bar. Keep the gap open
                # and retry on the next bar without disconnecting the stream.
                continue
            health_call(modules["stream_health"].repair_gap, gap, repaired, now_fn())

    def on_bar(bar):
        health_call(modules["stream_health"].record_component,
                    "MARKET_BAR_RECEIVED", now_fn(),
                    {"symbol": bar.symbol, "timestamp": bar.timestamp.isoformat()})
        if not session_open <= bar.timestamp < session_close:
            return
        received_at = now_fn()
        previous = pending_bars.get(bar.symbol)
        if previous is not None and previous.timestamp != bar.timestamp:
            if previous.timestamp + datetime.timedelta(minutes=1) <= received_at:
                persist_bar(previous, received_at)
                pending_bars.pop(bar.symbol, None)
        if bar.timestamp + datetime.timedelta(minutes=1) <= received_at:
            persist_bar(bar, received_at)
        else:
            pending_bars[bar.symbol] = bar

    def on_gap(bar, gaps):
        on_bar(bar)
        return health_call(modules["stream_health"].gaps_closed, gaps)

    def on_trade(raw):
        update = modules["trade_updates"].parse(raw)
        oms_connection = modules["oms"].connect(os.path.join(runtime_root, "oms.sqlite3"))
        try:
            state = modules["trade_updates"].apply(
                oms_connection, update, modules["oms"],
            )
        finally:
            oms_connection.close()
        health_call(modules["stream_health"].record_component,
                    "TRADE_LISTENING", now_fn(), {"intent_id": state.intent.intent_id})

    def failure(component, exc, count, delay):
        health_call(modules["stream_health"].record_component,
                    component + "_FAILURE", now_fn(), {"class": exc.__class__.__name__,
                                                      "message": str(exc),
                                                      "count": count, "delay": delay})

    def market_loop():
        try:
            modules["stream_runtime"].supervise(
                lambda: modules["stream_runtime"].run_market_connection(
                    credentials, symbols, on_bar, stop.is_set, socket_factory,
                    modules["alpaca_stream"], modules["stream_supervisor"], now_fn,
                    on_state, on_gap,
                ), stop.is_set, sleep,
                lambda *args: failure("MARKET", *args), maximum_failures=5,
            )
        except Exception as exc:
            fatal_errors.append(("market", exc))
            stop.set()

    def trade_loop():
        try:
            modules["stream_runtime"].supervise(
                lambda: modules["stream_runtime"].run_trade_connection(
                    credentials, on_trade, stop.is_set, socket_factory,
                    modules["alpaca_stream"], on_state,
                ), stop.is_set, sleep,
                lambda *args: failure("TRADE", *args), maximum_failures=5,
            )
        except Exception as exc:
            fatal_errors.append(("trade", exc))
            stop.set()

    threads = [threading.Thread(target=market_loop, daemon=True),
               threading.Thread(target=trade_loop, daemon=True)]
    for thread in threads:
        thread.start()
    try:
        duration = min(duration_seconds, (session_close - started_at).total_seconds())
        if external_stop is None:
            stop.wait(duration)
        else:
            deadline = time.monotonic() + duration
            while not stop.is_set() and not external_stop.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                stop.wait(min(1, remaining))
    finally:
        stop.set()
        for thread in threads:
            thread.join(timeout=30)
        if any(thread.is_alive() for thread in threads):
            raise StreamServiceError("stream threads did not stop safely")
        observed_at = now_fn()
        for symbol, pending in tuple(pending_bars.items()):
            if pending.timestamp + datetime.timedelta(minutes=1) <= observed_at:
                persist_bar(pending, observed_at)
                pending_bars.pop(symbol, None)
        result = health_call(modules["stream_health"].health, observed_at, 90, symbols)
        for component in ("MARKET", "TRADE"):
            health_call(modules["stream_health"].record_component,
                        component + "_STOPPED", observed_at, {})
    if fatal_errors:
        raise StreamServiceError(
            "stream service failed in %s" % ",".join(item[0] for item in fatal_errors)
        ) from fatal_errors[0][1]
    return result
