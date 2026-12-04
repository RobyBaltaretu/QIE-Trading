#!/usr/bin/env python3
"""Append-only, hash-chained IEX quote observations for later cost research."""

import hashlib
import json
import os
import sqlite3


GENESIS = "0" * 64
SCHEMA = "qie.quote-observation.v1"


class QuoteStoreError(ValueError):
    pass


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def connect(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS quote_observations(
          sequence INTEGER PRIMARY KEY AUTOINCREMENT,
          captured_at TEXT NOT NULL,
          document_json TEXT NOT NULL,
          previous_hash TEXT NOT NULL,
          event_hash TEXT NOT NULL UNIQUE
        )
    """)
    return connection


def verify(connection):
    previous = GENESIS
    count = 0
    for sequence, captured_at, document_json, stored_previous, event_hash in connection.execute(
            "SELECT sequence,captured_at,document_json,previous_hash,event_hash "
            "FROM quote_observations ORDER BY sequence"):
        if sequence != count + 1 or stored_previous != previous:
            raise QuoteStoreError("quote chain sequence or link is invalid")
        try:
            document = json.loads(document_json)
        except json.JSONDecodeError as exc:
            raise QuoteStoreError("quote chain document is invalid") from exc
        if (document.get("schema_version") != SCHEMA
                or document.get("captured_at") != captured_at
                or document.get("content_hash") != _hash({
                    key: value for key, value in document.items()
                    if key != "content_hash"})):
            raise QuoteStoreError("quote chain content integrity failed")
        expected = _hash({"captured_at": captured_at,
                          "document_json": document_json,
                          "previous_hash": previous})
        if expected != event_hash:
            raise QuoteStoreError("quote chain event integrity failed")
        previous = event_hash
        count += 1
    return previous, count


def append(connection, document):
    if (not isinstance(document, dict) or document.get("schema_version") != SCHEMA
            or document.get("content_hash") != _hash({
                key: value for key, value in document.items()
                if key != "content_hash"})):
        raise QuoteStoreError("quote document integrity failed")
    captured_at = document.get("captured_at")
    if not isinstance(captured_at, str):
        raise QuoteStoreError("quote capture timestamp is invalid")
    document_json = _canonical(document)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT captured_at,event_hash FROM quote_observations "
            "ORDER BY sequence DESC LIMIT 1").fetchone()
        if row and captured_at <= row[0]:
            raise QuoteStoreError("quote capture timestamp is not increasing")
        previous = row[1] if row else GENESIS
        event_hash = _hash({"captured_at": captured_at,
                            "document_json": document_json,
                            "previous_hash": previous})
        connection.execute(
            "INSERT INTO quote_observations(captured_at,document_json,previous_hash,event_hash) "
            "VALUES(?,?,?,?)",
            (captured_at, document_json, previous, event_hash))
    return event_hash
