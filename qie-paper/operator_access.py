#!/usr/bin/env python3
"""User-scoped DPAPI access token for sensitive paper account reads."""

import hmac
import os
import secrets
import tempfile


PREFIX = b"QIE/operator-access/v1:"


class OperatorAccessError(ValueError):
    pass


def default_path(environment=None):
    environment = os.environ if environment is None else environment
    root = environment.get("LOCALAPPDATA")
    if not root:
        raise OperatorAccessError("LOCALAPPDATA is unavailable")
    return os.path.join(root, "QIE", "secrets", "operator-access.dpapi")


def ensure(path, secret_store):
    path = os.path.abspath(os.fspath(path))
    if os.path.exists(path):
        load(path, secret_store)
        return False
    token = secrets.token_urlsafe(32)
    encrypted = secret_store._dpapi_protect(PREFIX + token.encode("ascii"))
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".qie-operator-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(encrypted)
            target.flush()
            os.fsync(target.fileno())
        if os.path.exists(path):
            return False
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return True


def load(path, secret_store):
    try:
        with open(path, "rb") as source:
            encrypted = source.read()
        raw = secret_store._dpapi_unprotect(encrypted)
    except (OSError, RuntimeError) as exc:
        raise OperatorAccessError("operator access store is unreadable") from exc
    if not raw.startswith(PREFIX):
        raise OperatorAccessError("operator access identity is invalid")
    try:
        token = raw[len(PREFIX):].decode("ascii")
    except UnicodeDecodeError as exc:
        raise OperatorAccessError("operator access identity is invalid") from exc
    if len(token) < 40 or not all(char.isalnum() or char in "-_" for char in token):
        raise OperatorAccessError("operator access token is invalid")
    return token


def verify(path, secret_store, candidate):
    if not isinstance(candidate, str) or len(candidate) > 256:
        return False
    try:
        expected = load(path, secret_store)
    except OperatorAccessError:
        return False
    return hmac.compare_digest(expected, candidate)
