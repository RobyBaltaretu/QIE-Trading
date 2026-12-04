#!/usr/bin/env python3
"""User-scoped DPAPI key for one-use QIE owner permits."""

import datetime
import json
import os
import secrets


PREFIX = b"QIE/owner-permit/v2:"
PERMIT_FILE_PREFIX = b"QIE/owner-permit-file/v2:"


class OwnerPermitSecretError(RuntimeError):
    pass


def default_path(environment=None):
    environment = os.environ if environment is None else environment
    root = environment.get("LOCALAPPDATA")
    if not root:
        raise OwnerPermitSecretError("LOCALAPPDATA is unavailable")
    return os.path.join(root, "QIE", "secrets", "owner-permit.dpapi")


def ensure(path, secret_store):
    path = os.path.abspath(os.fspath(path))
    if os.path.exists(path):
        load(path, secret_store)
        return False
    key = secrets.token_bytes(32)
    encrypted = secret_store._dpapi_protect(PREFIX + key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        load(path, secret_store)
        return False
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(encrypted)
            target.flush()
            os.fsync(target.fileno())
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return True


def load(path, secret_store):
    try:
        with open(path, "rb") as source:
            raw = secret_store._dpapi_unprotect(source.read())
    except (OSError, RuntimeError) as exc:
        raise OwnerPermitSecretError("owner permit secret is unavailable") from exc
    if not isinstance(raw, bytes) or len(raw) != len(PREFIX) + 32 or not raw.startswith(PREFIX):
        raise OwnerPermitSecretError("owner permit secret is invalid")
    return raw[len(PREFIX):]


def seal_permit(permit, secret_store):
    payload = {
        "recommendation_hash": permit.recommendation_hash,
        "approved_at": permit.approved_at.isoformat(),
        "expires_at": permit.expires_at.isoformat(),
        "nonce": permit.nonce,
        "approval_hash": permit.approval_hash,
    }
    return secret_store._dpapi_protect(PERMIT_FILE_PREFIX + json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8"))


def load_permit(path, secret_store, oms_module):
    try:
        with open(path, "rb") as source:
            raw = secret_store._dpapi_unprotect(source.read())
        if not raw.startswith(PERMIT_FILE_PREFIX):
            raise ValueError("permit prefix mismatch")
        payload = json.loads(raw[len(PERMIT_FILE_PREFIX):])
        if set(payload) != set(oms_module.OwnerPermit._fields):
            raise ValueError("permit fields mismatch")
        return oms_module.OwnerPermit(
            payload["recommendation_hash"],
            datetime.datetime.fromisoformat(payload["approved_at"]),
            datetime.datetime.fromisoformat(payload["expires_at"]),
            payload["nonce"], payload["approval_hash"],
        )
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as exc:
        raise OwnerPermitSecretError("owner permit file is invalid") from exc
