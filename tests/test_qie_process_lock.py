import os
import tempfile
import unittest

from _load import load


locks = load("qie-paper", "process_lock")


class ProcessLockTests(unittest.TestCase):
    def test_singleton_and_release(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "qie.lock")
            first = locks.ProcessLock(path).acquire()
            try:
                with self.assertRaises(locks.ProcessLockError):
                    locks.ProcessLock(path).acquire()
            finally:
                first.release()
            second = locks.ProcessLock(path).acquire()
            second.release()
            self.assertFalse(os.path.exists(path))

    def test_corrupt_lock_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "qie.lock")
            with open(path, "w", encoding="ascii") as output:
                output.write("not-json")
            with self.assertRaises(locks.ProcessLockError):
                locks.ProcessLock(path).acquire()


if __name__ == "__main__":
    unittest.main()
