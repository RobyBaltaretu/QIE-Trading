#!/usr/bin/env python3
"""OS-owned advisory lock for one local QIE paper process."""

import json
import os


class ProcessLockError(RuntimeError):
    pass


class ProcessLock:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.acquired = False
        self._file = None
        self._owner_pid = None

    @staticmethod
    def _lock(file):
        if os.name == "nt":
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    @staticmethod
    def _unlock(file):
        if os.name == "nt":
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_UN)

    def acquire(self):
        if self.acquired:
            raise ProcessLockError("QIE process lock is already held")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        file = open(self.path, "a+b")
        try:
            if os.fstat(file.fileno()).st_size == 0:
                file.write(b"\0")
                file.flush()
            try:
                self._lock(file)
            except OSError as exc:
                raise ProcessLockError("another QIE paper process is active") from exc
            file.seek(0)
            raw = file.read()
            if raw != b"\0":
                try:
                    payload = json.loads(raw.decode("ascii"))
                    if not isinstance(payload.get("pid"), int) or payload["pid"] <= 0:
                        raise ValueError("invalid pid")
                except (UnicodeError, ValueError, TypeError, AttributeError) as exc:
                    raise ProcessLockError("QIE process lock is unreadable") from exc
            file.seek(0)
            file.truncate()
            file.write(json.dumps({"pid": os.getpid()}, sort_keys=True).encode("ascii"))
            file.flush()
            os.fsync(file.fileno())
            self._file = file
            self._owner_pid = os.getpid()
            self.acquired = True
            return self
        except Exception:
            try:
                self._unlock(file)
            except OSError:
                pass
            file.close()
            raise

    def release(self):
        if not self.acquired:
            return
        if self._owner_pid != os.getpid():
            raise ProcessLockError("QIE process lock owner changed")
        try:
            self._unlock(self._file)
        finally:
            self._file.close()
            self._file = None
            self.acquired = False
            self._owner_pid = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, unused_type, unused_value, unused_traceback):
        self.release()
