import datetime
import hashlib
import unittest

from _load import load


adapter = load("qie-research", "alpaca_calendar")
clock = load("qie-research", "market_clock")
UTC = datetime.timezone.utc


class AlpacaCalendarTests(unittest.TestCase):
    def test_calendar_response_becomes_valid_xnys_snapshot(self):
        response_hash = hashlib.sha256(b"calendar").hexdigest()
        snapshot = adapter.parse_snapshot([
            {"date": "2026-11-25", "open": "09:30", "close": "16:00"},
            {"date": "2026-11-27", "open": "09:30", "close": "13:00"},
        ], response_hash, datetime.datetime(2026, 11, 1, tzinfo=UTC), clock)
        self.assertTrue(clock.validate_calendar(snapshot))
        self.assertFalse(snapshot.sessions[0].early_close)
        self.assertTrue(snapshot.sessions[1].early_close)
        self.assertEqual(snapshot.sessions[0].open_at.hour, 14)

    def test_malformed_or_duplicate_rows_fail_closed(self):
        digest = "a" * 64
        row = {"date": "2026-11-25", "open": "09:30", "close": "16:00"}
        with self.assertRaises(adapter.AlpacaCalendarError):
            adapter.parse_snapshot([row, row], digest,
                                   datetime.datetime(2026, 11, 1, tzinfo=UTC), clock)
        with self.assertRaises(adapter.AlpacaCalendarError):
            adapter.parse_snapshot([{**row, "extra": 1}], digest,
                                   datetime.datetime(2026, 11, 1, tzinfo=UTC), clock)

    def test_current_api_optional_session_fields_are_accepted(self):
        snapshot = adapter.parse_snapshot([{
            "date": "2026-12-02", "open": "09:30", "close": "16:00",
            "session_open": "0400", "session_close": "2000",
            "settlement_date": "2026-12-03",
        }], "a" * 64, datetime.datetime(2026, 12, 2, tzinfo=UTC), clock)
        self.assertEqual(snapshot.sessions[0].session_date, "2026-12-02")


if __name__ == "__main__":
    unittest.main()
