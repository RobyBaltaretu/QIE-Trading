import datetime
import os
import tempfile
import unittest

from _load import load


audit = load("qie-paper", "observability")
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=datetime.timezone.utc)


class ObservabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = audit.connect(os.path.join(self.temp.name, "audit.sqlite3"))

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def test_events_are_hash_chained_and_health_is_derived(self):
        audit.record(self.connection, audit.AuditEvent(
            "run-1", "recommendation", "INFO", "NO_TRADE", NOW,
            {"symbol": "TEST", "reason": "EVIDENCE_INSUFFICIENT"},
        ))
        audit.record(self.connection, audit.AuditEvent(
            "run-1", "oms", "WARNING", "SUBMISSION_UNKNOWN", NOW,
            {"intent_id": "intent-1"},
        ))
        health = audit.health(self.connection)
        self.assertEqual((health.total_events, health.warning_events), (2, 1))
        self.assertEqual((health.no_trade_events, health.unknown_submission_events), (1, 1))

    def test_secret_like_fields_and_tamper_are_rejected(self):
        for payload in ({"api_key": "value"}, {"nested": {"access_token": "value"}}):
            with self.assertRaises(audit.AuditError):
                audit.record(self.connection, audit.AuditEvent(
                    "run", "client", "INFO", "TEST", NOW, payload,
                ))
        audit.record(self.connection, audit.AuditEvent(
            "run", "client", "INFO", "OK", NOW, {"status": "ready"},
        ))
        self.connection.execute(
            "UPDATE paper_audit_events SET payload_json = '{}' WHERE sequence = 1"
        )
        with self.assertRaises(audit.AuditError):
            audit.verify(self.connection)


if __name__ == "__main__":
    unittest.main()
