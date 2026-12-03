import datetime
import os
import tempfile
import unittest

from _load import load


observation = load("qie-paper", "paper_observation")
NOW = datetime.datetime(2026, 12, 2, 21, 22, tzinfo=datetime.timezone.utc)


def report(market_open=False):
    return {
        "status": "READ_ONLY_OK", "captured_at": NOW.isoformat(),
        "account_status": "ACTIVE", "account_blocked": False,
        "market_open": market_open, "next_close": "2026-12-03T21:00:00+00:00",
        "assets": [{"symbol": "SPY", "active": True, "tradable": True,
                    "asset_class": "us_equity"}],
        "open_order_count": 0, "broker_position_count": 0,
        "positions_match": True, "evidence_hash": "a" * 64,
    }


class PaperObservationTests(unittest.TestCase):
    def test_success_staleness_and_error_keep_last_safe_report(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "paper-observation.json")
            self.assertFalse(observation.snapshot(path, NOW)["available"])
            observation.record_success(path, report())
            fresh = observation.snapshot(path, NOW + datetime.timedelta(seconds=5))
            self.assertTrue(fresh["fresh"])
            self.assertEqual(fresh["report"]["account_status"], "ACTIVE")
            observation.record_failure(path, NOW + datetime.timedelta(seconds=6))
            stale = observation.snapshot(path, NOW + datetime.timedelta(seconds=361))
            self.assertTrue(stale["available"])
            self.assertFalse(stale["fresh"])
            self.assertIsNotNone(stale["last_error_at"])
            self.assertNotIn("buying_power", str(stale))

    def test_open_session_has_shorter_freshness_window(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "paper-observation.json")
            observation.record_success(path, report(market_open=True))
            self.assertFalse(observation.snapshot(
                path, NOW + datetime.timedelta(seconds=91))["fresh"])

    def test_unexpected_report_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                observation.record_success(os.path.join(root, "report.json"),
                                           {**report(), "buying_power": "1000"})


if __name__ == "__main__":
    unittest.main()
