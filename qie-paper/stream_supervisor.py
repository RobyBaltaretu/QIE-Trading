#!/usr/bin/env python3
"""Connection, heartbeat and gap supervision for the QIE IEX stream."""

import datetime
from enum import Enum
from typing import NamedTuple


class StreamError(ValueError):
    pass


class ConnectionState(str, Enum):
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    AUTHENTICATED = "AUTHENTICATED"
    SUBSCRIBED = "SUBSCRIBED"
    DEGRADED = "DEGRADED"


class SupervisorState(NamedTuple):
    connection: ConnectionState
    subscribed_symbols: tuple
    last_message_at: object
    last_sequence_by_symbol: tuple
    open_gaps: tuple
    reconnect_attempt: int
    next_reconnect_at: object


INITIAL_STATE = SupervisorState(
    ConnectionState.DISCONNECTED, (), None, (), (), 0, None,
)


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _sequences(state):
    return dict(state.last_sequence_by_symbol)


def begin_connect(state, now):
    now = _utc(now)
    if not isinstance(state, SupervisorState) or now is None or state.connection not in {
            ConnectionState.DISCONNECTED, ConnectionState.DEGRADED}:
        raise StreamError("stream cannot begin connect from current state")
    return state._replace(connection=ConnectionState.CONNECTING, next_reconnect_at=None)


def authenticated(state, now):
    now = _utc(now)
    if now is None or state.connection != ConnectionState.CONNECTING:
        raise StreamError("stream authentication transition is invalid")
    return state._replace(connection=ConnectionState.AUTHENTICATED, last_message_at=now)


def subscribed(state, symbols, now):
    now = _utc(now)
    symbols = tuple(sorted(str(symbol).strip().upper() for symbol in symbols))
    if (now is None or state.connection != ConnectionState.AUTHENTICATED
            or not symbols or len(symbols) > 25 or len(set(symbols)) != len(symbols)):
        raise StreamError("stream subscription is invalid")
    return state._replace(
        connection=(ConnectionState.DEGRADED if state.open_gaps
                    else ConnectionState.SUBSCRIBED),
        subscribed_symbols=symbols, last_message_at=now,
        reconnect_attempt=0, next_reconnect_at=None,
    )


def on_event(state, symbol, sequence, received_at):
    received_at = _utc(received_at)
    symbol = str(symbol).strip().upper()
    if (received_at is None or state.connection not in {
            ConnectionState.SUBSCRIBED, ConnectionState.DEGRADED}
            or symbol not in state.subscribed_symbols
            or not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0):
        raise StreamError("stream event is invalid")
    sequences = _sequences(state)
    previous = sequences.get(symbol)
    gaps = set(state.open_gaps)
    if previous is not None:
        if sequence <= previous:
            raise StreamError("stream event is duplicate or reordered")
        if sequence > previous + 1:
            gaps.add((symbol, previous + 1, sequence - 1))
    sequences[symbol] = sequence
    connection = ConnectionState.DEGRADED if gaps else ConnectionState.SUBSCRIBED
    return state._replace(
        connection=connection, last_message_at=received_at,
        last_sequence_by_symbol=tuple(sorted(sequences.items())),
        open_gaps=tuple(sorted(gaps)),
    )


def close_gap(state, symbol, first_sequence, last_sequence):
    gap = (str(symbol).strip().upper(), first_sequence, last_sequence)
    gaps = set(state.open_gaps)
    if gap not in gaps:
        raise StreamError("stream gap does not exist")
    gaps.remove(gap)
    return state._replace(
        connection=(ConnectionState.SUBSCRIBED if not gaps else ConnectionState.DEGRADED),
        open_gaps=tuple(sorted(gaps)),
    )


def heartbeat_check(state, now, maximum_silence_seconds=10):
    now, last = _utc(now), _utc(state.last_message_at)
    if (now is None or last is None or not isinstance(maximum_silence_seconds, int)
            or maximum_silence_seconds <= 0):
        raise StreamError("heartbeat check is invalid")
    if now < last:
        raise StreamError("heartbeat clock moved backwards")
    if (now - last).total_seconds() > maximum_silence_seconds:
        return state._replace(connection=ConnectionState.DEGRADED)
    return state


def disconnected(state, now):
    now = _utc(now)
    if now is None:
        raise StreamError("disconnect timestamp is invalid")
    attempt = state.reconnect_attempt + 1
    delay = min(60, 2 ** min(attempt, 6))
    return state._replace(
        connection=ConnectionState.DISCONNECTED,
        reconnect_attempt=attempt,
        next_reconnect_at=now + datetime.timedelta(seconds=delay),
    )
