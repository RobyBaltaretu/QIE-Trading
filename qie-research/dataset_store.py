#!/usr/bin/env python3
"""Atomic local storage and verification of raw Alpaca research bundles."""

import hashlib
import json
import os
import tempfile


class DatasetStoreError(ValueError):
    pass


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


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
            "pages": page_entries,
        }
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


def verify_bundle(directory):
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
    return {"manifest": manifest, "manifest_hash": _sha256(manifest_bytes)}
