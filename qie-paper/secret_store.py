#!/usr/bin/env python3
"""User-scoped encrypted storage for Alpaca paper credentials on Windows."""

import ctypes
import json
import os
import tempfile
from ctypes import wintypes


SCHEMA = "qie.alpaca-paper-secret.v1"


class SecretStoreError(RuntimeError):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _blob(data):
    buffer = ctypes.create_string_buffer(data)
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))), buffer


def _dpapi_protect(data):
    if os.name != "nt":
        raise SecretStoreError("Windows DPAPI is required")
    source, source_buffer = _blob(data)
    entropy, entropy_buffer = _blob(b"QIE/AlpacaPaper/v1")
    output = _Blob()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptProtectData(
            ctypes.byref(source), "QIE Alpaca Paper", ctypes.byref(entropy),
            None, None, 0x1, ctypes.byref(output)):
        raise SecretStoreError("DPAPI encryption failed")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)
        del source_buffer, entropy_buffer


def _dpapi_unprotect(data):
    if os.name != "nt":
        raise SecretStoreError("Windows DPAPI is required")
    source, source_buffer = _blob(data)
    entropy, entropy_buffer = _blob(b"QIE/AlpacaPaper/v1")
    output = _Blob()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(
            ctypes.byref(source), None, ctypes.byref(entropy), None, None,
            0x1, ctypes.byref(output)):
        raise SecretStoreError("DPAPI decryption failed")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)
        del source_buffer, entropy_buffer


def default_path(environment=None):
    environment = os.environ if environment is None else environment
    root = environment.get("LOCALAPPDATA")
    if not root:
        raise SecretStoreError("LOCALAPPDATA is unavailable")
    return os.path.join(root, "QIE", "secrets", "alpaca-paper.dpapi")


def _validate_pair(key_id, secret_key):
    if (not isinstance(key_id, str) or not key_id.strip().startswith("PK")
            or len(key_id.strip()) <= 2 or not isinstance(secret_key, str)
            or not secret_key.strip()
            or any(not 33 <= ord(ch) <= 126 for ch in key_id.strip() + secret_key.strip())):
        raise SecretStoreError("expected paper credentials with a PK key ID")


def save(path, key_id, secret_key, protect=_dpapi_protect):
    if (not isinstance(key_id, str) or not key_id.strip()
            or not isinstance(secret_key, str) or not secret_key.strip()
            or not callable(protect)):
        raise SecretStoreError("paper credentials are incomplete")
    _validate_pair(key_id, secret_key)
    path = os.path.abspath(os.fspath(path))
    payload = json.dumps({
        "schema_version": SCHEMA,
        "key_id": key_id.strip(),
        "secret_key": secret_key.strip(),
        "trading_host": "paper-api.alpaca.markets",
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encrypted = protect(payload)
    if not isinstance(encrypted, bytes) or not encrypted:
        raise SecretStoreError("secret encryption returned no data")
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".qie-secret-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(encrypted)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    except Exception:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return path


def save_from_environment(path, environment=None, protect=_dpapi_protect):
    environment = os.environ if environment is None else environment
    key_id = environment.get("ALPACA_API_KEY_ID")
    secret_key = environment.get("ALPACA_API_SECRET_KEY")
    if key_id is None or secret_key is None:
        raise SecretStoreError("Alpaca paper environment secrets are unavailable")
    return save(path, key_id, secret_key, protect=protect)


def load(path, credentials_type, unprotect=_dpapi_unprotect):
    path = os.path.abspath(os.fspath(path))
    try:
        with open(path, "rb") as source:
            encrypted = source.read()
    except OSError as exc:
        raise SecretStoreError("paper secret store is unreadable") from exc
    try:
        decrypted = unprotect(encrypted)
        if not isinstance(decrypted, bytes):
            raise SecretStoreError("invalid decrypted payload type")
        payload = json.loads(decrypted.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
        raise SecretStoreError("paper secret store is invalid") from exc
    if (not isinstance(payload, dict)
            or set(payload) != {"schema_version", "key_id", "secret_key", "trading_host"}
            or payload["schema_version"] != SCHEMA
            or payload["trading_host"] != "paper-api.alpaca.markets"):
        raise SecretStoreError("paper secret identity is invalid")
    _validate_pair(payload["key_id"], payload["secret_key"])
    return credentials_type(payload["key_id"], payload["secret_key"])


def delete(path):
    path = os.path.abspath(os.fspath(path))
    if not os.path.exists(path):
        return False
    os.unlink(path)
    return True
