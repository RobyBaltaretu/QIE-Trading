import datetime
import json
import os
import tempfile
import unittest
import urllib.parse

from _load import load


quotes = load("qie-paper", "quote_observation")
fetch = load("qie-research", "alpaca_fetch")
NOW = datetime.datetime(2026, 12, 4, 15, 0, tzinfo=datetime.timezone.utc)


class Credentials:
    def headers(self):
        return {"APCA-API-KEY-ID": "fixture", "APCA-API-SECRET-KEY": "private"}


def quote(timestamp, bid=100, ask=100.10, bid_size=2, ask_size=3):
    return {"t": timestamp, "bp": bid, "ap": ask,
            "bs": bid_size, "as": ask_size, "bx": "V", "ax": "V"}


class QuoteObservationTests(unittest.TestCase):
    def test_get_only_provenance_spread_freshness_and_no_credentials_at_rest(self):
        calls = []

        def sender(method, url, headers, body, timeout):
            calls.append((method, url, body))
            self.assertEqual(method, "GET")
            self.assertIsNone(body)
            self.assertEqual(urllib.parse.urlparse(url).hostname, "data.alpaca.markets")
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(query, {"symbols": [",".join(quotes.SYMBOLS)],
                                     "feed": ["iex"]})
            self.assertNotIn("private", url)
            return fetch.HttpResponse(200, json.dumps({"quotes": {
                "SPY": quote("2026-12-04T14:59:55.123456789Z"),
                "AAPL": quote("2026-12-04T14:59:50Z", 101, 100),
                "MSFT": quote("2026-12-04T14:59:50Z", bid_size=0),
            }}).encode())

        document = quotes.capture(Credentials(), sender, NOW)
        self.assertEqual(len(calls), 1)
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "quotes.json")
            quotes.publish(path, document)
            with open(path, "rb") as source:
                self.assertNotIn(b"private", source.read())
            current = quotes.snapshot(path, NOW)
            self.assertEqual(current["scope"], "IEX_ONLY_NOT_NBBO")
            self.assertEqual(current["items"][0]["spread"], "0.1")
            self.assertTrue(current["items"][0]["fresh"])
            self.assertEqual(current["items"][1]["status"], "INVALID_QUOTE")
            self.assertEqual(current["items"][2]["status"], "INVALID_QUOTE")
            self.assertEqual(current["items"][3]["status"], "NO_QUOTE")
            late = quotes.snapshot(path, NOW + datetime.timedelta(seconds=31))
            self.assertFalse(late["items"][0]["fresh"])
            quotes.record_failure(path, NOW + datetime.timedelta(minutes=1))
            self.assertIsNotNone(quotes.snapshot(path, NOW)["last_error_at"])

    def test_bad_response_and_corrupted_cache_fail_closed(self):
        def sender(method, url, headers, body, timeout):
            return fetch.HttpResponse(200, b'{"quotes":{"EVIL":{"bp":10}}}')

        with self.assertRaises(quotes.QuoteObservationError):
            quotes.capture(Credentials(), sender, NOW)
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "quotes.json")
            self.assertFalse(quotes.snapshot(path, NOW)["available"])
            with open(path, "w", encoding="utf-8") as target:
                target.write('{"schema_version":"qie.quote-observation.v1"}')
            with self.assertRaises(quotes.QuoteObservationError):
                quotes.snapshot(path, NOW)


if __name__ == "__main__":
    unittest.main()
