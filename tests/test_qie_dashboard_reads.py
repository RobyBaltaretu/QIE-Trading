import datetime
import os
import tempfile
import unittest

from _load import load


reads = load("qie-paper", "dashboard_reads")
stream = load("qie-paper", "stream_health")
protocol = load("qie-paper", "alpaca_stream")
audit = load("qie-paper", "observability")
NOW = datetime.datetime(2026, 12, 2, 15, 30, tzinfo=datetime.timezone.utc)


class DashboardReadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = self.temp.name

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_sources_and_invalid_symbol(self):
        self.assertEqual(reads.bars(self.root, "SPY", stream)["bars"], [])
        self.assertEqual(reads.audit(self.root, audit)["events"], [])
        with self.assertRaises(ValueError):
            reads.bars(self.root, "../../secret", stream)

    def test_verified_bars_are_bounded_and_tampering_fails(self):
        path = os.path.join(self.root, "stream-health.sqlite3")
        connection = stream.connect(path)
        try:
            for index in range(3):
                bar = protocol.MinuteBar(
                    "SPY", NOW + datetime.timedelta(minutes=index),
                    "100", "101", "99", str(100 + index), "1000", 10, "100",
                )
                stream.record_bar(connection, bar, NOW + datetime.timedelta(minutes=index))
            result = reads.bars(self.root, "SPY", stream, limit=2)
            self.assertTrue(result["verified"])
            self.assertEqual([x["close"] for x in result["bars"]], ["101", "102"])
            self.assertEqual(result["unrepaired_gap_count"], 0)
            self.assertEqual(result["bars"][0]["source"], "STREAM")
            connection.execute("UPDATE minute_bars SET bar_json='{}' WHERE minute=(SELECT MIN(minute) FROM minute_bars)")
            connection.commit()
            with self.assertRaises(stream.StreamHealthError):
                reads.bars(self.root, "SPY", stream)
        finally:
            connection.close()

    def test_audit_pagination_keeps_payload_private(self):
        connection = audit.connect(os.path.join(self.root, "audit.sqlite3"))
        try:
            for index in range(3):
                audit.record(connection, audit.AuditEvent(
                    "run-1", "preflight", "INFO", "CHECK_%d" % index,
                    NOW + datetime.timedelta(seconds=index), {"private_note": "hidden"},
                ))
            first = reads.audit(self.root, audit, limit=2)
            self.assertTrue(first["verified"])
            self.assertEqual(len(first["events"]), 2)
            self.assertEqual(first["next_before"], 2)
            self.assertNotIn("private_note", str(first))
            second = reads.audit(self.root, audit, before=first["next_before"], limit=2)
            self.assertEqual([x["sequence"] for x in second["events"]], [1])
            self.assertIsNone(second["next_before"])
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
