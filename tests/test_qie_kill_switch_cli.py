import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from _load import load


cli = load("qie-paper", "operator_cli")
locks = load("qie-paper", "process_lock")
ledger = load("qie-paper", "risk_ledger")


class KillSwitchCliTests(unittest.TestCase):
    def test_owner_permit_command_is_blocked_before_checkpoints(self):
        with tempfile.TemporaryDirectory() as root:
            root = os.path.realpath(root)
            modules = cli._modules()
            modules["runtime"].default_root = lambda: root
            with mock.patch.object(cli, "_modules", return_value=modules), self.assertRaisesRegex(ValueError, "checkpoints"):
                cli.main(["--runtime-root", root,
                          "--secret-path", os.path.join(root, "unused.dpapi"),
                          "owner-permit-issue", "--recommendation-hash", "a" * 64])
            self.assertFalse(any(name.startswith("owner-permit-")
                                 for name in os.listdir(root)))

    def test_panel_lock_does_not_block_kill_switch(self):
        with tempfile.TemporaryDirectory() as root:
            root = os.path.realpath(root)
            held = locks.ProcessLock(os.path.join(root, "qie-paper.lock")).acquire()
            try:
                modules = cli._modules()
                modules["runtime"].default_root = lambda: root
                with mock.patch.object(cli, "_modules", return_value=modules), contextlib.redirect_stdout(io.StringIO()):
                    result = cli.main(["--runtime-root", root,
                                       "--secret-path", os.path.join(root, "unused.dpapi"),
                                       "kill-switch",
                                       "--reason", "test while panel lock held"])
                self.assertEqual(result, 0)
                connection = ledger.connect(os.path.join(root, "risk.sqlite3"))
                try:
                    import datetime
                    self.assertTrue(ledger.state(connection, datetime.datetime.now(
                        datetime.timezone.utc)).kill_switch)
                finally:
                    connection.close()
            finally:
                held.release()
