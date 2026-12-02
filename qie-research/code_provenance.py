#!/usr/bin/env python3
"""Deterministic source-tree provenance without depending on Git availability."""

import hashlib
import os
from typing import NamedTuple


class CodeFile(NamedTuple):
    path: str
    sha256: str


class CodeSnapshot(NamedTuple):
    root: str
    files: tuple
    code_hash: str


class CodeProvenanceError(ValueError):
    pass


def snapshot(root, directories=("qie-research", "qie-paper")):
    root = os.path.abspath(os.fspath(root))
    files = []
    for directory in directories:
        target = os.path.join(root, directory)
        if not os.path.isdir(target):
            raise CodeProvenanceError("source directory is missing")
        for current, unused_directories, names in os.walk(target):
            for name in sorted(names):
                if not name.endswith(".py"):
                    continue
                path = os.path.join(current, name)
                with open(path, "rb") as source:
                    digest = hashlib.sha256(source.read()).hexdigest()
                relative = os.path.relpath(path, root).replace("\\", "/")
                files.append(CodeFile(relative, digest))
    files.sort()
    if not files:
        raise CodeProvenanceError("source snapshot is empty")
    hasher = hashlib.sha256()
    for item in files:
        hasher.update(item.path.encode("utf-8") + b"\0" + item.sha256.encode("ascii") + b"\n")
    return CodeSnapshot(root, tuple(files), hasher.hexdigest())
