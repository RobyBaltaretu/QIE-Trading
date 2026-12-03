import datetime
import os
import tempfile
import unittest

from _load import load


ledger = load("qie-paper", "risk_ledger")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class RiskLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = ledger.connect(os.path.join(self.temp.name, "risk-ledger.sqlite3"))

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def test_daily_weekly_drawdown_and_duplicate_settlement(self):
        ledger.record_settlement(self.connection, "a" * 64, "2026-12-01", -1_500, NOW)
        state = ledger.state(self.connection, NOW)
        self.assertFalse(state.execution_allowed)
        self.assertIn("DAILY_LOSS_STOP", state.reasons)
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.record_settlement(self.connection, "a" * 64, "2026-12-01", -1, NOW)

    def test_high_water_drawdown_and_one_way_kill_switch(self):
        ledger.record_settlement(self.connection, "a" * 64, "2026-11-30", 2_500, NOW)
        ledger.record_settlement(self.connection, "b" * 64, "2026-12-01", -5_000, NOW)
        state = ledger.state(self.connection, NOW)
        self.assertEqual(state.drawdown_minor, 5_000)
        self.assertIn("DRAWDOWN_PAUSE", state.reasons)
        ledger.activate_kill_switch(self.connection, "operator test", NOW)
        self.assertTrue(ledger.state(self.connection, NOW).kill_switch)
        self.assertEqual(ledger.verify(self.connection)[1], 3)

    def test_existing_unversioned_settlement_is_not_revalued(self):
        path = os.path.join(self.temp.name, "legacy.sqlite3")
        connection = ledger.connect(path)
        ledger.record_settlement(connection, "c" * 64, "2026-12-01", -100, NOW)
        connection.execute("DELETE FROM paper_risk_policy")
        connection.close()
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.connect(path)


if __name__ == "__main__":
    unittest.main()
