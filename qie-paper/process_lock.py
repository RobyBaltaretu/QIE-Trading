#!/usr/bin/env python3
"""Crash-recoverable single-process lock for the local QIE paper runtime."""

import json
import os


class ProcessLockError(RuntimeError):
    pass


class ProcessLock:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.acquired = False

    @staticmethod
    def _alive(pid):
        if os.name == "nt":
            import ctypes
            process_query_limited_information = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(
                process_query_limited_information, False, pid,
            )
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        payload = json.dumps({"pid": os.getpid()}, sort_keys=True).encode("ascii")
        for attempt in range(2):
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(descriptor, "wb") as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                self.acquired = True
                return self
            except FileExistsError as exc:
                try:
                    with open(self.path, encoding="ascii") as source:
                        pid = int(json.load(source)["pid"])
                except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                    raise ProcessLockError("QIE process lock is unreadable") from exc
                if self._alive(pid):
                    raise ProcessLockError("another QIE paper process is active") from exc
                if attempt == 0:
                    try:
                        os.unlink(self.path)
                    except OSError as unlink_error:
                        raise ProcessLockError("stale QIE process lock cannot be removed") from unlink_error
        raise ProcessLockError("QIE process lock could not be acquired")

    def release(self):
        if self.acquired:
            try:
                os.unlink(self.path)
            finally:
                self.acquired = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, unused_type, unused_value, unused_traceback):
        self.release()
