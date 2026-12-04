#!/usr/bin/env python3
"""Point-in-time conservative USD/EUR rates from the official ECB XML feed.

ECB rates are quoted as USD per EUR. QIE stores EUR per USD and deliberately
makes each observation usable only from 00:00 UTC on the following day. This
avoids look-ahead around the approximately 16:00 CET publication time.
"""

import datetime
import hashlib
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


ECB_HISTORY_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml"
SCHEMA = "qie.fx-rate.v1"
MAX_AGE = datetime.timedelta(hours=96)
MIN_EUR_PER_USD = Decimal("0.5")
MAX_EUR_PER_USD = Decimal("1.5")


class EcbFxError(ValueError):
    pass


class FxRate(NamedTuple):
    schema_version: str
    base_currency: str
    quote_currency: str
    event_at: datetime.datetime
    available_at: datetime.datetime
    quote_per_base: str
    source_hash: str


class FxSnapshot(NamedTuple):
    source_url: str
    retrieved_at: datetime.datetime
    response_hash: str
    rates: tuple


def _utc(value):
    if (not isinstance(value, datetime.datetime) or value.tzinfo is None
            or value.utcoffset() is None):
        return None
    return value.astimezone(datetime.timezone.utc)


def parse_history(raw_body, retrieved_at):
    retrieved_at = _utc(retrieved_at)
    if not isinstance(raw_body, (bytes, bytearray)) or retrieved_at is None:
        raise EcbFxError("ECB response provenance is invalid")
    response_hash = hashlib.sha256(bytes(raw_body)).hexdigest()
    try:
        root = ET.fromstring(bytes(raw_body))
    except ET.ParseError as exc:
        raise EcbFxError("ECB response is not valid XML") from exc
    rows = []
    for day_node in root.iter():
        day_text = day_node.attrib.get("time")
        if day_text is None:
            continue
        try:
            day = datetime.date.fromisoformat(day_text)
        except ValueError as exc:
            raise EcbFxError("ECB observation date is invalid") from exc
        usd_nodes = [node for node in day_node if node.attrib.get("currency") == "USD"]
        if len(usd_nodes) != 1:
            raise EcbFxError("ECB USD observation is missing or duplicated")
        try:
            usd_per_eur = Decimal(usd_nodes[0].attrib["rate"])
        except (KeyError, InvalidOperation) as exc:
            raise EcbFxError("ECB USD rate is invalid") from exc
        if not usd_per_eur.is_finite() or usd_per_eur <= 0:
            raise EcbFxError("ECB USD rate must be positive")
        event_at = datetime.datetime.combine(day, datetime.time(), datetime.timezone.utc)
        available_at = event_at + datetime.timedelta(days=1)
        if available_at > retrieved_at + datetime.timedelta(days=1):
            raise EcbFxError("ECB response contains a future observation")
        quote = Decimal(1) / usd_per_eur
        source_hash = hashlib.sha256(
            (response_hash + day_text + usd_nodes[0].attrib["rate"]).encode("utf-8"),
        ).hexdigest()
        rows.append(FxRate(
            SCHEMA, "USD", "EUR", event_at, available_at,
            format(quote, ".12f"), source_hash,
        ))
    rows.sort(key=lambda item: item.event_at)
    if not rows or len({item.event_at for item in rows}) != len(rows):
        raise EcbFxError("ECB history is empty or duplicated")
    return FxSnapshot(ECB_HISTORY_URL, retrieved_at, response_hash, tuple(rows))


def rate_at(snapshot, decision_at):
    decision_at = _utc(decision_at)
    if not isinstance(snapshot, FxSnapshot) or decision_at is None:
        raise EcbFxError("FX selection input is invalid")
    eligible = []
    for rate in snapshot.rates:
        event_at = _utc(getattr(rate, "event_at", None))
        available_at = _utc(getattr(rate, "available_at", None))
        if (not isinstance(rate, FxRate) or rate.schema_version != SCHEMA
                or rate.base_currency != "USD" or rate.quote_currency != "EUR"
                or event_at is None or available_at is None
                or available_at < event_at or not isinstance(rate.source_hash, str)
                or len(rate.source_hash) != 64):
            raise EcbFxError("ECB rate provenance is invalid")
        if available_at <= decision_at:
            eligible.append(rate)
    if not eligible:
        raise EcbFxError("no point-in-time ECB rate is available")
    selected = max(eligible, key=lambda rate: rate.event_at)
    try:
        rate = Decimal(selected.quote_per_base)
    except (InvalidOperation, TypeError) as exc:
        raise EcbFxError("ECB rate is invalid") from exc
    if (decision_at - selected.event_at >= MAX_AGE or not rate.is_finite()
            or not MIN_EUR_PER_USD <= rate <= MAX_EUR_PER_USD):
        raise EcbFxError("ECB rate is stale or outside the plausibility band")
    return selected


def fetch(sender, clock, timeout_seconds=15):
    if not callable(sender) or not callable(clock) or timeout_seconds <= 0:
        raise EcbFxError("ECB fetch controls are invalid")
    status, body = sender(ECB_HISTORY_URL, timeout_seconds)
    if status != 200 or not isinstance(body, bytes):
        raise EcbFxError("ECB fetch did not return HTTP 200 bytes")
    return parse_history(body, clock())


def urllib_sender(url, timeout_seconds):
    request = urllib.request.Request(
        url, headers={"Accept": "application/xml", "User-Agent": "QIE-research/1"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
