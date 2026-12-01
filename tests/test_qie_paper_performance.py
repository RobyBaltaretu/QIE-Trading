import datetime
import os
import tempfile
import unittest

from _load import load


performance = load("qie-paper", "performance")
NOW = datetime.datetime(2026, 12, 1, 20, tzinfo=datetime.timezone.utc)


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = performance.connect(os.path.join(self.temp.name, "performance.sqlite3"))

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def test_all_recommendations_and_outcomes_are_recorded(self):
        performance.record_recommendation(
            self.connection, "a" * 64, "2026-12-01", "NO_TRADE",
            "ORB_LONG_V1", "0.1", NOW,
        )
        performance.record_recommendation(
            self.connection, "b" * 64, "2026-12-01", "READY_FOR_OWNER_PAPER_APPROVAL",
            "ORB_LONG_V1", "0.2", NOW,
        )
        performance.record_outcome(
            self.connection, "b" * 64, "2026-12-01", "-0.1", "STOP", NOW,
        )
        progress = performance.progress(self.connection)
        self.assertEqual((progress.sessions_observed, progress.recommendations,
                          progress.no_trade, progress.completed_trades), (1, 2, 1, 1))
        self.assertEqual(progress.mean_expectation_error_r, "-0.3")
        self.assertEqual(progress.certification_sessions_remaining, 59)

    def test_no_trade_outcome_and_duplicates_fail(self):
        performance.record_recommendation(
            self.connection, "a" * 64, "2026-12-01", "NO_TRADE",
            "ORB_LONG_V1", "0", NOW,
        )
        with self.assertRaises(performance.PerformanceError):
            performance.record_outcome(
                self.connection, "a" * 64, "2026-12-01", "0", "NONE", NOW,
            )
        with self.assertRaises(performance.PerformanceError):
            performance.record_recommendation(
                self.connection, "a" * 64, "2026-12-01", "NO_TRADE",
                "ORB_LONG_V1", "0", NOW,
            )
        with self.assertRaises(performance.PerformanceError):
            performance.record_outcome(
                self.connection, "a" * 64, "2026-12-02", "0", "NONE", NOW,
            )


if __name__ == "__main__":
    unittest.main()
