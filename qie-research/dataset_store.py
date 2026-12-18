#!/usr/bin/env python3
"""Atomic local storage and verification of raw Alpaca research bundles."""

import datetime
import hashlib
import io
import itertools
import json
import os
import tempfile
import zipfile


class DatasetStoreError(ValueError):
    pass


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def _partitions(bars):
    def key(bar):
        return bar.symbol, bar.event_start.astimezone(datetime.timezone.utc).date().isoformat()
    for pair, rows in itertools.groupby(bars, key):
        yield pair, tuple(rows)


def _columns(rows):
    for name in rows[0]._fields:
        values = [getattr(row, name) for row in rows]
        yield name, [v.isoformat() if isinstance(v, datetime.datetime) else v for v in values]


def _write_minutes(directory, bars):
    index = []
    for (symbol, day), rows in _partitions(bars):
        filename = "minutes-%08d.zip" % len(index)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, values in _columns(rows):
                info = zipfile.ZipInfo(name + ".json", (1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                archive.writestr(info, _canonical(values), compress_type=zipfile.ZIP_DEFLATED)
        raw = buffer.getvalue()
        with open(os.path.join(directory, filename), "xb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        index.append(dict(file=filename, symbol=symbol, utc_day=day,
                          rows=len(rows), sha256=_sha256(raw)))
    return index


def _read_partition(directory, entry, number, fields):
    filename = "minutes-%08d.zip" % number
    if (entry.get("file") != filename or type(entry.get("rows")) is not int
            or not 1 <= entry["rows"] <= 1440):
        raise DatasetStoreError("invalid minute partition")
    try:
        with open(os.path.join(directory, filename), "rb") as source:
            raw = source.read()
        if _sha256(raw) != entry["sha256"]:
            raise DatasetStoreError("minute partition hash mismatch")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if len(set(archive.namelist())) != len(archive.namelist()):
                raise DatasetStoreError("duplicate column")
            result = {}
            for name in fields:
                with archive.open(name + ".json") as column:
                    data = column.read(2_000_001)
                if len(data) > 2_000_000:
                    raise DatasetStoreError("oversized minute column")
                values = json.loads(data)
                if not isinstance(values, list) or len(values) != entry["rows"]:
                    raise DatasetStoreError("inconsistent column length")
                result[name] = values
            return result
    except (OSError, KeyError, zipfile.BadZipFile, UnicodeError, json.JSONDecodeError) as exc:
        raise DatasetStoreError("unreadable column archive") from exc


def read_minutes(directory, manifest_hash, symbol, utc_day, fields):
    """Project selected columns only. Require the externally pinned bundle digest."""
    manifest = _manifest(directory)
    if manifest["manifest_hash"] != manifest_hash or not fields:
        raise DatasetStoreError("invalid projection or untrusted manifest")
    for number, entry in enumerate(manifest["manifest"].get("minute_partitions", [])):
        if (entry["symbol"], entry["utc_day"]) == (symbol, utc_day):
            return _read_partition(directory, entry, number, fields)
    raise DatasetStoreError("minute partition not found")


def persist_bundle(root, dataset, fetched_pages, dataset_module):
    root = os.path.abspath(os.fspath(root))
    fetched_pages = tuple(fetched_pages)
    dataset_module.validate_dataset(dataset)
    if not fetched_pages or tuple(
            page.response_hash for page in fetched_pages) != dataset.source_page_hashes:
        raise DatasetStoreError("raw pages do not match frozen dataset")
    target = os.path.join(root, dataset.dataset_id)
    if os.path.exists(target):
        raise DatasetStoreError("dataset bundle already exists")
    os.makedirs(root, exist_ok=True)
    temporary = tempfile.mkdtemp(prefix=".qie-dataset-", dir=root)
    try:
        page_entries = []
        for index, page in enumerate(fetched_pages, 1):
            if _sha256(page.raw_body) != page.response_hash:
                raise DatasetStoreError("raw page hash mismatch")
            filename = "page-%04d.json" % index
            path = os.path.join(temporary, filename)
            with open(path, "xb") as output:
                output.write(page.raw_body)
                output.flush()
                os.fsync(output.fileno())
            page_entries.append({
                "file": filename, "request_url": page.request_url,
                "request_hash": page.request_hash,
                "response_hash": page.response_hash,
                "retrieved_at": page.retrieved_at.isoformat(),
            })
        manifest = {
            "format": "qie.dataset-bundle.v1",
            "dataset_id": dataset.dataset_id,
            "dataset_manifest_hash": dataset.manifest_hash,
            "created_at": dataset.created_at.isoformat(),
            "provider": dataset.provider,
            "feed": dataset.feed,
            "symbols": list(dataset.symbols),
            "bars_hash": dataset.bars_hash,
            "source_page_hashes": list(dataset.source_page_hashes),
            "availability_model": {
                "version": dataset.availability_model.version,
                "delay_seconds": dataset.availability_model.delay_seconds,
                "basis": dataset.availability_model.basis,
                "empirically_verified": dataset.availability_model.empirically_verified,
                "evidence_hash": dataset.availability_model.evidence_hash,
            },
            "certification_eligible": dataset.certification_eligible,
            "license_label": dataset.license_label,
            "exclusions": [{field: getattr(item, field) for field in item._fields}
                           for item in dataset.exclusions],
            "pages": page_entries,
        }
        if dataset.bars and dataset.bars[0].timeframe_seconds == 60:
            manifest["minute_partitions"] = _write_minutes(temporary, dataset.bars)
        manifest_bytes = _canonical(manifest)
        with open(os.path.join(temporary, "manifest.json"), "xb") as output:
            output.write(manifest_bytes)
            output.flush()
            os.fsync(output.fileno())
        os.rename(temporary, target)
        return {"directory": target, "manifest_hash": _sha256(manifest_bytes)}
    except Exception:
        if os.path.isdir(temporary):
            for name in os.listdir(temporary):
                os.unlink(os.path.join(temporary, name))
            os.rmdir(temporary)
        raise


def _manifest(directory):
    directory = os.path.abspath(os.fspath(directory))
    try:
        with open(os.path.join(directory, "manifest.json"), "rb") as source:
            manifest_bytes = source.read()
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DatasetStoreError("dataset manifest is unreadable") from exc
    if (manifest.get("format") != "qie.dataset-bundle.v1"
            or os.path.basename(directory) != manifest.get("dataset_id")
            or not isinstance(manifest.get("pages"), list)
            or not manifest["pages"]):
        raise DatasetStoreError("dataset manifest identity is invalid")
    return {"manifest": manifest, "manifest_hash": _sha256(manifest_bytes)}


def verify_bundle(directory):
    verified = _manifest(directory)
    manifest = verified["manifest"]
    observed = []
    for page in manifest["pages"]:
        if set(page) != {"file", "request_url", "request_hash", "response_hash", "retrieved_at"}:
            raise DatasetStoreError("dataset page manifest is invalid")
        filename = page["file"]
        if os.path.basename(filename) != filename or not filename.endswith(".json"):
            raise DatasetStoreError("dataset page path is invalid")
        try:
            with open(os.path.join(directory, filename), "rb") as source:
                raw = source.read()
        except OSError as exc:
            raise DatasetStoreError("dataset raw page is unreadable") from exc
        if _sha256(raw) != page["response_hash"]:
            raise DatasetStoreError("dataset raw page hash mismatch")
        observed.append(page["response_hash"])
    if observed != manifest.get("source_page_hashes"):
        raise DatasetStoreError("dataset page ordering mismatch")
    for index, entry in enumerate(manifest.get("minute_partitions", [])):
        _read_partition(directory, entry, index, ())
    return verified


def load_bundle(directory, adapter_module, dataset_module):
    verified = verify_bundle(directory)
    manifest = verified["manifest"]
    required = {"created_at", "provider", "feed", "symbols", "license_label",
                "exclusions", "availability_model"}
    if not required.issubset(manifest):
        raise DatasetStoreError("dataset bundle lacks reconstructable provenance")
    if manifest["provider"] != "ALPACA" or manifest["feed"] not in ("IEX", "SIP"):
        raise DatasetStoreError("dataset provider or feed is invalid")
    parsed_pages = []
    first_request = None
    seen_tokens = set()
    for page in manifest["pages"]:
        try:
            retrieved_at = datetime.datetime.fromisoformat(page["retrieved_at"])
            with open(os.path.join(directory, page["file"]), "rb") as source:
                raw = source.read()
            request = adapter_module.parse_request_url(page["request_url"], now=retrieved_at)
            parsed = adapter_module.parse_bars_page(raw, request, retrieved_at)
            if parsed.request_hash != page["request_hash"] or parsed.response_hash != page["response_hash"]:
                raise DatasetStoreError("source page hash mismatch")
            if first_request is None:
                first_request = request._replace(page_token=None)
            if first_request.timeframe == "1Min" or request.timeframe == "1Min":
                expected = parsed_pages[-1].next_page_token if parsed_pages else None
                if (request != first_request._replace(page_token=expected)
                        or request.page_token in seen_tokens):
                    raise DatasetStoreError("minute pagination chain mismatch")
                seen_tokens.add(request.page_token)
            parsed_pages.append(parsed)
        except (OSError, ValueError) as exc:
            raise DatasetStoreError("dataset page cannot be reconstructed") from exc
    if first_request.timeframe == "1Min" and parsed_pages[-1].next_page_token is not None:
        raise DatasetStoreError("minute pagination is incomplete")
    model_raw = manifest["availability_model"]
    try:
        model = dataset_module.AvailabilityModel(
            model_raw["version"], model_raw["delay_seconds"], model_raw["basis"],
            model_raw["empirically_verified"], model_raw["evidence_hash"],
        )
        exclusions = tuple(dataset_module.SessionExclusion(**item)
                           for item in manifest["exclusions"])
        created_at = datetime.datetime.fromisoformat(manifest["created_at"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DatasetStoreError("dataset manifest reconstruction fields are invalid") from exc
    rebuilt = dataset_module.build_dataset(
        tuple(parsed_pages), model, exclusions, created_at, manifest["license_label"],
    )
    if (rebuilt.feed != manifest["feed"] or rebuilt.dataset_id != manifest["dataset_id"]
            or rebuilt.manifest_hash != manifest["dataset_manifest_hash"]
            or rebuilt.bars_hash != manifest["bars_hash"]
            or list(rebuilt.symbols) != manifest["symbols"]):
        raise DatasetStoreError("reconstructed dataset does not match manifest")
    if "minute_partitions" in manifest:
        index = manifest["minute_partitions"]
        if not rebuilt.bars or rebuilt.bars[0].timeframe_seconds != 60:
            raise DatasetStoreError("unexpected minute archive")
        for number, (pair, rows) in enumerate(_partitions(rebuilt.bars)):
            if number >= len(index) or pair != (index[number]["symbol"], index[number]["utc_day"]):
                raise DatasetStoreError("minute partition identity mismatch")
            actual = _read_partition(directory, index[number], number, rows[0]._fields)
            if _canonical(actual) != _canonical(dict(_columns(rows))):
                raise DatasetStoreError("minute columns disagree with raw evidence")
        if number + 1 != len(index):
            raise DatasetStoreError("extra minute partitions")
    return rebuilt
