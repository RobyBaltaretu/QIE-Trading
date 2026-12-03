#!/usr/bin/env python3
"""Durable local store for independently verifiable availability observations."""

import datetime
import sqlite3


class AvailabilityStoreError(ValueError):
    pass


def connect(path):
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS observations (
            symbol TEXT NOT NULL,
            event_start TEXT NOT NULL,
            timeframe_seconds INTEGER NOT NULL,
            polling_started_at TEXT NOT NULL,
            last_absent_at TEXT NOT NULL,
            first_present_at TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            absent_response_hash TEXT NOT NULL,
            present_response_hash TEXT NOT NULL,
            PRIMARY KEY(symbol, event_start)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS observations_v2 (
            symbol TEXT NOT NULL,
            event_start TEXT NOT NULL,
            timeframe_seconds INTEGER NOT NULL,
            polling_started_at TEXT NOT NULL,
            last_absent_at TEXT,
            first_present_at TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            absent_response_hash TEXT,
            present_response_hash TEXT NOT NULL,
            PRIMARY KEY(symbol, event_start)
        )
    """)
    return connection


def add(connection, item, evidence_module):
    evidence_module.build_evidence(
        (item,), minimum_observations=1, minimum_sessions=1,
        maximum_poll_gap_seconds=10, safety_margin_seconds=5,
    )
    try:
        with connection:
            if connection.execute(
                    "SELECT 1 FROM observations WHERE symbol=? AND event_start=?",
                    (item.symbol, item.event_start.isoformat())).fetchone():
                raise AvailabilityStoreError("availability observation already exists")
            connection.execute(
                "INSERT INTO observations_v2 VALUES (?,?,?,?,?,?,?,?,?)",
                (item.symbol, item.event_start.isoformat(), item.timeframe_seconds,
                 item.polling_started_at.isoformat(),
                 item.last_absent_at.isoformat() if item.last_absent_at else None,
                 item.first_present_at.isoformat(), item.request_hash,
                 item.absent_response_hash, item.present_response_hash),
            )
    except sqlite3.IntegrityError as exc:
        raise AvailabilityStoreError("availability observation already exists") from exc


def all_observations(connection, evidence_module):
    rows = []
    tables = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name IN ('observations','observations_v2')",
    )}
    for table in ("observations", "observations_v2"):
        if table not in tables:
            continue
        rows.extend(connection.execute(
            "SELECT symbol,event_start,timeframe_seconds,polling_started_at,last_absent_at,"
            "first_present_at,request_hash,absent_response_hash,present_response_hash "
            "FROM " + table,
        ).fetchall())
    rows.sort(key=lambda row: (row[1], row[0]))
    result = []
    for row in rows:
        values = list(row)
        for index in (1, 3, 4, 5):
            if index == 4 and values[index] is None:
                continue
            try:
                values[index] = datetime.datetime.fromisoformat(values[index])
            except ValueError as exc:
                raise AvailabilityStoreError("stored availability timestamp is invalid") from exc
        result.append(evidence_module.AvailabilityObservation(*values))
    if result:
        evidence_module.build_evidence(
            tuple(result), minimum_observations=1, minimum_sessions=1,
            maximum_poll_gap_seconds=10, safety_margin_seconds=5,
        )
    return tuple(result)
