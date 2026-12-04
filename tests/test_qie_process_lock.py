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
            # Keep the inode stable: unlinking it lets a contender lock a new inode.
            self.assertTrue(os.path.exists(path))
            with open(path, encoding="ascii") as source:
                self.assertEqual(__import__("json").load(source)["pid"], os.getpid())

    def test_corrupt_lock_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "qie.lock")
            with open(path, "w", encoding="ascii") as output:
                output.write("not-json")
            with self.assertRaises(locks.ProcessLockError):
                locks.ProcessLock(path).acquire()


if __name__ == "__main__":
    unittest.main()
