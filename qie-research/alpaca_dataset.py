#!/usr/bin/env python3
"""Frozen point-in-time dataset normalization for parsed Alpaca IEX pages."""

import datetime
import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


DATASET_SCHEMA = "qie.alpaca-frozen-dataset.v1"


class DatasetError(ValueError):
    pass


class AvailabilityModel(NamedTuple):
    version: str
    delay_seconds: int
    basis: str
    empirically_verified: bool
    evidence_hash: object


class FrozenBar(NamedTuple):
    symbol: str
    feed: str
    timeframe_seconds: int
    event_start: datetime.datetime
    event_end: datetime.datetime
    available_at: datetime.datetime
    open: str
    high: str
    low: str
    close: str
    volume: str
    trade_count: int
    vwap: str
    price_basis: str
    source_response_hash: str


class SessionExclusion(NamedTuple):
    symbol: str
    session_date: str
    reason: str
    evidence_hash: str


class FrozenDataset(NamedTuple):
    schema_version: str
    dataset_id: str
    provider: str
    feed: str
    created_at: datetime.datetime
    symbols: tuple
    bars: tuple
    bars_hash: str
    source_page_hashes: tuple
    availability_model: AvailabilityModel
    exclusions: tuple
    exclusions_hash: str
    license_label: str
    certification_eligible: bool
    manifest_hash: str


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _decimal(value, name):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise DatasetError("%s is invalid" % name) from exc
    if not result.is_finite():
        raise DatasetError("%s is not finite" % name)
    return result


def _jsonable(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {key: _jsonable(getattr(value, key)) for key in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _hash(value):
    return hashlib.sha256(json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def build_dataset(pages, model, exclusions, created_at, license_label="ALPACA_MARKET_DATA_TERMS"):
    pages, exclusions = tuple(pages), tuple(exclusions)
    created_at = _utc(created_at)
    if (created_at is None or not isinstance(model, AvailabilityModel)
            or model.version not in ("qie.bar-end-delay.v1", "qie.capture-time.v1")
            or not isinstance(model.delay_seconds, int)
            or isinstance(model.delay_seconds, bool) or not 0 <= model.delay_seconds <= 900
            or model.basis != ("PAGE_RETRIEVED_AT" if model.version == "qie.capture-time.v1"
                               else "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY")
            or not isinstance(model.empirically_verified, bool)
            or (model.empirically_verified and not _is_hash(model.evidence_hash))
            or (not model.empirically_verified and model.evidence_hash is not None)
            or not str(license_label).strip() or not pages):
        raise DatasetError("dataset model or provenance is invalid")
    version = getattr(pages[0], "adapter_version", None)
    profiles = {"qie.alpaca-iex-history.v1": ("IEX", 300),
                "qie.alpaca-iex-minute.v2": ("IEX", 60),
                "qie.alpaca-sip-minute.v2": ("SIP", 60)}
    if version not in profiles:
        raise DatasetError("unknown history profile")
    feed, duration = profiles[version]
    if model.version == "qie.capture-time.v1" and (
            duration != 60 or model.delay_seconds or model.empirically_verified):
        raise DatasetError("capture time requires unverified minute history")
    eligible = model.empirically_verified and duration == 300
    frozen = []
    page_hashes = []
    identities = set()
    last_input = {}
    for page in pages:
        if (getattr(page, "adapter_version", None) != version
                or not _is_hash(getattr(page, "response_hash", None))
                or not _is_hash(getattr(page, "request_hash", None))):
            raise DatasetError("parsed Alpaca page provenance is invalid")
        captured = _utc(page.retrieved_at)
        if captured is None or captured > created_at:
            raise DatasetError("invalid page retrieval time")
        if page.response_hash in page_hashes:
            raise DatasetError("source page is duplicated")
        page_hashes.append(page.response_hash)
        for bar in page.bars:
            start = _utc(bar.timestamp)
            if start is None:
                raise DatasetError("bar timestamp is invalid")
            end = start + datetime.timedelta(seconds=duration)
            available = end + datetime.timedelta(seconds=model.delay_seconds)
            if captured < max(available, end + datetime.timedelta(seconds=30)):
                raise DatasetError("bar incomplete or unavailable at retrieval")
            if duration == 60:
                if captured < start + datetime.timedelta(minutes=16) or start.second or start.microsecond:
                    raise DatasetError("invalid delayed minute")
                # Historical downloads prove observation at retrieval only.
                available = captured
            if available > created_at:
                raise DatasetError("dataset contains a bar unavailable at creation")
            identity = (bar.symbol, start)
            if identity in identities:
                raise DatasetError("dataset bar is duplicated across pages")
            identities.add(identity)
            if bar.symbol in last_input and start <= last_input[bar.symbol]:
                raise DatasetError("dataset pages are duplicate or reordered")
            last_input[bar.symbol] = start
            values = tuple(_decimal(getattr(bar, field), field) for field in (
                "open", "high", "low", "close", "volume", "vwap",
            ))
            if (min(values[:4]) <= 0 or values[4] < 0 or values[5] <= 0
                    or values[1] < max(values[:4]) or values[2] > min(values[:4])):
                raise DatasetError("dataset bar values are invalid")
            frozen.append(FrozenBar(
                bar.symbol, feed, duration, start, end, available,
                *(format(value, "f") for value in values[:4]),
                format(values[4], "f"), bar.trade_count, format(values[5], "f"),
                "RAW", page.response_hash,
            ))
    frozen.sort(key=lambda bar: (bar.symbol, bar.event_start))
    allowed_reasons = {
        "MISSING_BARS", "HALT", "EARLY_CLOSE", "CORPORATE_ACTION_UNRESOLVED",
        "OUTSIDE_REGULAR_HOURS", "QUALITY_FAILURE",
    }
    for exclusion in exclusions:
        if (not isinstance(exclusion, SessionExclusion)
                or exclusion.reason not in allowed_reasons
                or not _is_hash(exclusion.evidence_hash)):
            raise DatasetError("session exclusion is invalid")
        try:
            datetime.date.fromisoformat(exclusion.session_date)
        except (TypeError, ValueError) as exc:
            raise DatasetError("session exclusion date is invalid") from exc
    bars_hash = _hash(tuple(frozen))
    exclusions_hash = _hash(exclusions)
    symbols = tuple(sorted({bar.symbol for bar in frozen}))
    projection = {
        "schema_version": DATASET_SCHEMA,
        "provider": "ALPACA",
        "feed": feed,
        "created_at": created_at,
        "symbols": symbols,
        "bars_hash": bars_hash,
        "source_page_hashes": tuple(page_hashes),
        "availability_model": model,
        "exclusions_hash": exclusions_hash,
        "license_label": license_label,
        "certification_eligible": eligible,
    }
    manifest_hash = _hash(projection)
    return FrozenDataset(
        DATASET_SCHEMA, "dataset-" + manifest_hash[:24], "ALPACA", feed,
        created_at, symbols, tuple(frozen), bars_hash, tuple(page_hashes), model,
        exclusions, exclusions_hash, license_label, eligible,
        manifest_hash,
    )


def validate_dataset(dataset):
    if not isinstance(dataset, FrozenDataset) or dataset.schema_version != DATASET_SCHEMA:
        raise DatasetError("unsupported frozen dataset")
    if dataset.bars_hash != _hash(dataset.bars) or dataset.exclusions_hash != _hash(dataset.exclusions):
        raise DatasetError("frozen dataset content hash mismatch")
    projection = {
        "schema_version": dataset.schema_version, "provider": dataset.provider,
        "feed": dataset.feed, "created_at": dataset.created_at,
        "symbols": dataset.symbols, "bars_hash": dataset.bars_hash,
        "source_page_hashes": dataset.source_page_hashes,
        "availability_model": dataset.availability_model,
        "exclusions_hash": dataset.exclusions_hash,
        "license_label": dataset.license_label,
        "certification_eligible": dataset.certification_eligible,
    }
    if (dataset.manifest_hash != _hash(projection)
            or dataset.dataset_id != "dataset-" + dataset.manifest_hash[:24]):
        raise DatasetError("frozen dataset manifest hash mismatch")
    return True
