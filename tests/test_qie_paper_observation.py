import datetime
import os
import tempfile
import unittest
from unittest import mock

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
    def test_transient_windows_replace_denial_keeps_latest_complete_report(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "paper-observation.json")
            observation.record_success(path, report())
            original = os.replace
            attempts = 0

            def transient_denial(source, target):
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    raise PermissionError("reader briefly holds file")
                return original(source, target)

            with mock.patch.object(observation.os, "replace", side_effect=transient_denial):
                observation.record_failure(path, NOW + datetime.timedelta(seconds=6))
            self.assertEqual(attempts, 2)
            snapshot = observation.snapshot(path, NOW + datetime.timedelta(seconds=7))
            self.assertEqual(snapshot["report"]["account_status"], "ACTIVE")
            self.assertIsNotNone(snapshot["last_error_at"])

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
