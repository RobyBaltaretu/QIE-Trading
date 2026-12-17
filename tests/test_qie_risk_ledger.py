import datetime
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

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

    def anchor(self):
        return ledger.RiskAnchor(os.path.join(self.temp.name, "risk.head"), b"f" * 32)

    def test_signed_head_rejects_rewrite_truncation_and_missing_anchor(self):
        anchor = self.anchor()
        db = self.connection
        ledger.bind_anchor(db, anchor, initialize=True)
        ledger.record_settlement(db, "a" * 64, "2026-12-01", -250, NOW)
        self.assertEqual(ledger.state(db, NOW).daily_loss_minor, 250)
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.bind_anchor(db, ledger.RiskAnchor(anchor.path, b"x" * 32))
        ledger.bind_anchor(db, anchor)
        row = db.execute("SELECT event_type,entity_id,occurred_at,payload_json,previous_hash "
                         "FROM paper_risk_events").fetchone()
        data = dict(zip(("event_type", "entity_id", "occurred_at", "payload_json", "previous_hash"), row))
        data["payload_json"] = data["payload_json"].replace("-250", "0")
        db.execute("UPDATE paper_risk_events SET payload_json=?,event_hash=?",
                   (data["payload_json"], ledger._hash(data)))
        with self.assertRaisesRegex(ledger.RiskLedgerError, "head mismatch"):
            ledger.verify(db)
        db.execute("DELETE FROM paper_risk_events")
        with self.assertRaisesRegex(ledger.RiskLedgerError, "head mismatch"):
            ledger.state(db, NOW)
        anchor.path.unlink()
        with self.assertRaisesRegex(ledger.RiskLedgerError, "missing risk anchor"):
            ledger.bind_anchor(db, anchor, initialize=True)
        self.assertFalse(anchor.path.exists())
        ledger.emergency_latch(db, "incident", NOW)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM paper_kill_latch").fetchone()[0], 1)

    def test_failed_publication_rolls_back_and_restart_requires_key(self):
        db = self.connection
        anchor = self.anchor()
        ledger.bind_anchor(db, anchor, initialize=True)
        with mock.patch.object(anchor, "publish", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                ledger.record_settlement(db, "a" * 64, "2026-12-01", -250, NOW)
        self.assertEqual(ledger.verify(db), (ledger.GENESIS, 0))
        ledger.record_settlement(db, "a" * 64, "2026-12-01", -250, NOW)
        db.close()
        self.connection = ledger.connect(os.path.join(self.temp.name, "risk-ledger.sqlite3"))
        with self.assertRaisesRegex(ledger.RiskLedgerError, "anchor required"):
            ledger.state(self.connection, NOW)
        ledger.bind_anchor(self.connection, anchor, initialize=True)
        self.assertEqual(ledger.state(self.connection, NOW).daily_loss_minor, 250)

    def test_no_enrollment_of_unverified_history(self):
        ledger.record_settlement(self.connection, "a" * 64, "2026-12-01", -300, NOW)
        with self.assertRaisesRegex(ledger.RiskLedgerError, "reconciliation"):
            ledger.bind_anchor(self.connection, self.anchor(), initialize=True)

    def test_daily_weekly_drawdown_and_duplicate_settlement(self):
        ledger.record_settlement(self.connection, "a" * 64, "2026-12-01", -300, NOW)
        state = ledger.state(self.connection, NOW)
        self.assertFalse(state.execution_allowed)
        self.assertIn("DAILY_LOSS_STOP", state.reasons)
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.record_settlement(self.connection, "a" * 64, "2026-12-01", -1, NOW)

    def test_high_water_drawdown_and_one_way_kill_switch(self):
        ledger.record_settlement(self.connection, "a" * 64, "2026-11-30", 500,
                                 NOW - datetime.timedelta(days=1))
        ledger.record_settlement(self.connection, "b" * 64, "2026-12-01", -1_000, NOW)
        state = ledger.state(self.connection, NOW)
        self.assertEqual(state.drawdown_minor, 1_000)
        self.assertIn("DRAWDOWN_PAUSE", state.reasons)
        ledger.activate_kill_switch(self.connection, "operator test", NOW)
        self.assertTrue(ledger.state(self.connection, NOW).kill_switch)
        self.assertEqual(ledger.verify(self.connection)[1], 3)

    def test_kill_latch_survives_clock_rollback_and_event_deletion(self):
        ledger.activate_kill_switch(self.connection, "operator stop", NOW)
        self.assertTrue(ledger.state(self.connection, NOW - datetime.timedelta(days=1)).kill_switch)
        self.connection.execute("DELETE FROM paper_risk_events")
        self.assertTrue(ledger.state(self.connection, NOW).kill_switch)
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("DELETE FROM paper_kill_latch")

    def test_new_york_risk_day_does_not_reset_at_utc_midnight(self):
        ledger.record_settlement(self.connection, "a" * 64, "2026-12-01", -300, NOW)
        later = datetime.datetime(2026, 12, 2, 0, 30, tzinfo=UTC)
        state = ledger.state(self.connection, later)
        self.assertEqual(state.daily_loss_minor, 300)
        self.assertFalse(state.execution_allowed)
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.record_settlement(self.connection, "b" * 64, "2026-12-02", -1, later)

    def test_new_york_dst_boundaries(self):
        self.assertEqual(ledger._new_york_date(
            datetime.datetime(2026, 3, 8, 4, 30, tzinfo=UTC)), datetime.date(2026, 3, 7))
        self.assertEqual(ledger._new_york_date(
            datetime.datetime(2026, 3, 8, 7, 30, tzinfo=UTC)), datetime.date(2026, 3, 8))
        self.assertEqual(ledger._new_york_date(
            datetime.datetime(2026, 11, 1, 4, 30, tzinfo=UTC)), datetime.date(2026, 11, 1))

    def test_weekly_budget_rolls_over_on_new_york_monday(self):
        friday = datetime.datetime(2026, 12, 4, 15, tzinfo=UTC)
        ledger.record_settlement(self.connection, "e" * 64, "2026-12-04", -300, friday)
        sunday_evening = datetime.datetime(2026, 12, 7, 0, 30, tzinfo=UTC)
        monday_morning = datetime.datetime(2026, 12, 7, 5, 30, tzinfo=UTC)
        self.assertEqual(ledger.state(self.connection, sunday_evening).weekly_loss_minor, 300)
        self.assertEqual(ledger.state(self.connection, monday_morning).weekly_loss_minor, 0)

    def test_existing_unversioned_settlement_is_not_revalued(self):
        path = os.path.join(self.temp.name, "legacy.sqlite3")
        connection = ledger.connect(path)
        ledger.record_settlement(connection, "c" * 64, "2026-12-01", -100, NOW)
        connection.execute("DELETE FROM paper_risk_policy")
        connection.close()
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.connect(path)

    def test_adr_0006_only_unsigned_empty_unlatched_v3_can_migrate(self):
        for case in ("empty", "signed", "latched", "settled"):
            path = os.path.join(self.temp.name, case + ".sqlite3")
            db = ledger.connect(path)
            if case == "signed":
                ledger.bind_anchor(db, self.anchor(), initialize=True)
            elif case == "latched":
                ledger.emergency_latch(db, "stop", NOW)
            elif case == "settled":
                ledger.record_settlement(db, "x", "2026-12-01", -1, NOW)
            db.execute("UPDATE paper_risk_policy SET schema_version='qie.paper-risk.v3',capital_minor=20000")
            db.close()
            if case == "empty":
                migrated = ledger.connect(path)
                self.assertEqual(ledger.state(migrated, NOW).capital_minor, 50000)
                migrated.close()
            else:
                with self.assertRaises(ledger.RiskLedgerError):
                    ledger.connect(path)

    def test_empty_staged_policy_migrates_but_activity_blocks(self):
        empty_path = os.path.join(self.temp.name, "empty-v2.sqlite3")
        connection = ledger.connect(empty_path)
        connection.execute("UPDATE paper_risk_policy SET schema_version=?,capital_minor=? WHERE id=1",
                           ("qie.paper-risk.v2", 100_000))
        connection.close()
        migrated = ledger.connect(empty_path)
        try:
            self.assertEqual(migrated.execute(
                "SELECT schema_version,capital_minor FROM paper_risk_policy"
            ).fetchone(), (ledger.POLICY_SCHEMA, 50_000))
        finally:
            migrated.close()

        active_path = os.path.join(self.temp.name, "active-v2.sqlite3")
        connection = ledger.connect(active_path)
        ledger.record_settlement(connection, "d" * 64, "2026-12-01", -1, NOW)
        connection.execute("UPDATE paper_risk_policy SET schema_version=?,capital_minor=? WHERE id=1",
                           ("qie.paper-risk.v2", 100_000))
        connection.close()
        with self.assertRaises(ledger.RiskLedgerError):
            ledger.connect(active_path)
        check = sqlite3.connect(active_path)
        try:
            self.assertEqual(check.execute(
                "SELECT schema_version,capital_minor FROM paper_risk_policy"
            ).fetchone(), ("qie.paper-risk.v2", 100_000))
        finally:
            check.close()


if __name__ == "__main__":
    unittest.main()
