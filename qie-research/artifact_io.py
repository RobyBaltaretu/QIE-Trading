#!/usr/bin/env python3
"""Atomic, content-addressed JSON artifacts for QIE local evidence."""

import datetime
import hashlib
import json
import os
import tempfile
from decimal import Decimal
from enum import Enum


class ArtifactError(ValueError):
    pass


def _jsonable(value):
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return {field: _jsonable(getattr(value, field)) for field in value._fields}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ArtifactError("artifact contains an unsupported value")


def digest(value):
    return hashlib.sha256(json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def persist(root, kind, value):
    kind = str(kind).strip().lower().replace("_", "-")
    if not kind or any(character not in "abcdefghijklmnopqrstuvwxyz0123456789-" for character in kind):
        raise ArtifactError("artifact kind is invalid")
    payload = json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    directory = os.path.abspath(os.path.join(os.fspath(root), kind))
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "%s-%s.json" % (kind, digest))
    if os.path.exists(path):
        return {"path": path, "content_hash": digest, "created": False}
    descriptor, temporary = tempfile.mkstemp(prefix=".qie-artifact-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    except Exception:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return {"path": path, "content_hash": digest, "created": True}


def load(path):
    try:
        with open(path, "rb") as source:
            payload = source.read()
        value = json.loads(payload.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArtifactError("artifact is unreadable") from exc
    digest = hashlib.sha256(payload).hexdigest()
    if not os.path.basename(path).endswith("-%s.json" % digest):
        raise ArtifactError("artifact content hash does not match its filename")
    return value, digest
