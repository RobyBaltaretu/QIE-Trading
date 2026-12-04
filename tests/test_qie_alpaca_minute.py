import datetime
import hashlib
import json
import unittest

from _load import load


minute = load("qie-research", "alpaca_minute")
protocol = load("qie-paper", "alpaca_stream")
client = load("qie-research", "alpaca_fetch")
config = load("qie-paper", "config")
UTC = datetime.timezone.utc


class AlpacaMinuteRepairTests(unittest.TestCase):
    def test_fetch_is_get_only_and_requires_exact_iex_coverage(self):
        calls = []

        def sender(method, url, headers, body, timeout):
            calls.append((method, url, body))
            return client.HttpResponse(200, json.dumps({"bars": [{
                "t": "2026-12-01T15:01:00Z", "o": 100, "h": 101,
                "l": 99, "c": 100.5, "v": 1000, "n": 50, "vw": 100.2,
            }], "next_page_token": None}).encode())

        bars = minute.fetch_gap(
            "SPY", 29935621, 29935621, config.Credentials("id", "secret"),
            sender, lambda: datetime.datetime(2026, 12, 1, 15, 2, tzinfo=UTC),
            protocol, client,
        )
        self.assertEqual((bars[0].symbol, calls[0][0], calls[0][2]),
                         ("SPY", "GET", None))
        self.assertIn("feed=iex", calls[0][1])

    def test_incomplete_repair_fails_closed(self):
        def sender(*unused):
            return client.HttpResponse(200, b'{"bars":[],"next_page_token":null}')
        with self.assertRaises(minute.MinuteRepairError):
            minute.fetch_gap(
                "SPY", 29935621, 29935621, config.Credentials("id", "secret"),
                sender, lambda: datetime.datetime.now(UTC), protocol, client,
            )

    def test_null_bars_mean_no_historical_minute_not_an_invalid_shape(self):
        def sender(*unused):
            return client.HttpResponse(200, b'{"bars":null,"next_page_token":null}')
        with self.assertRaisesRegex(minute.MinuteRepairError, "NO_IEX_BAR_RETURNED"):
            minute.fetch_gap(
                "SPY", 29935621, 29935621, config.Credentials("id", "secret"),
                sender, lambda: datetime.datetime.now(UTC), protocol, client,
            )

    def test_probe_records_exact_response_hash_and_missing_minutes(self):
        raw = b'{"bars":null,"next_page_token":null}'
        def sender(method, url, headers, body, timeout):
            self.assertEqual((method, body), ("GET", None))
            return client.HttpResponse(200, raw)
        result = minute.probe_gap(
            "SPY", 29935621, 29935621, config.Credentials("id", "secret"),
            sender, lambda: datetime.datetime(2026, 12, 4, tzinfo=UTC),
            protocol, client)
        self.assertEqual(result["status"], "NO_IEX_BAR_RETURNED")
        self.assertEqual(result["missing_minutes"], [29935621])
        self.assertEqual(result["response_hash"], hashlib.sha256(raw).hexdigest())
        self.assertNotIn("bars", result)


if __name__ == "__main__":
    unittest.main()
