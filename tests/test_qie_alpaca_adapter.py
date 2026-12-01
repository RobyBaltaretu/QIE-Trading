import datetime
import json
import unittest

from _load import load


adapter = load("qie-research", "alpaca_adapter")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 11, 1, 14, 30, tzinfo=UTC)
END = datetime.datetime(2026, 11, 1, 15, 30, tzinfo=UTC)
RETRIEVED = datetime.datetime(2026, 11, 2, tzinfo=UTC)


def body(items=None, symbol="SPY", token=None):
    if items is None:
        items = [{
            "t": "2026-11-01T14:30:00Z", "o": 100, "h": 101,
            "l": 99, "c": 100.5, "v": 1000, "n": 50, "vw": 100.2,
        }]
    return json.dumps({"bars": {symbol: items}, "next_page_token": token}).encode()


class AlpacaAdapterTests(unittest.TestCase):
    def request(self):
        return adapter.build_historical_request(("SPY",), START, END)

    def test_request_is_locked_to_free_iex_raw_five_minute_policy(self):
        request = self.request()
        url = adapter.request_url(request)
        self.assertIn("timeframe=5Min", url)
        self.assertIn("feed=iex", url)
        self.assertIn("adjustment=raw", url)
        self.assertNotIn("key", url.lower())
        self.assertEqual(adapter.request_fingerprint(request), adapter.request_fingerprint(request))

    def test_response_is_parsed_with_raw_bytes_hash_and_pagination(self):
        page = adapter.parse_bars_page(body(token="next-1"), self.request(), RETRIEVED)
        self.assertEqual(page.bars[0].symbol, "SPY")
        self.assertEqual(page.next_page_token, "next-1")
        self.assertEqual(len(page.response_hash), 64)

    def test_unrequested_future_reordered_and_invalid_geometry_fail(self):
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_bars_page(body(symbol="AAPL"), self.request(), RETRIEVED)
        future = [{"t": "2026-11-03T14:30:00Z", "o": 1, "h": 2, "l": 1, "c": 2, "v": 1, "n": 1, "vw": 1}]
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_bars_page(body(future), self.request(), RETRIEVED)
        duplicate = json.loads(body().decode())["bars"]["SPY"] * 2
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_bars_page(body(duplicate), self.request(), RETRIEVED)
        invalid = [{"t": "2026-11-01T14:30:00Z", "o": 2, "h": 1, "l": 1, "c": 2, "v": 1, "n": 1, "vw": 1}]
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_bars_page(body(invalid), self.request(), RETRIEVED)

    def test_request_caps_symbols_and_rejects_policy_mutation(self):
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.build_historical_request(tuple("S%02d" % i for i in range(26)), START, END)
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.request_url(self.request()._replace(feed="sip"))

    def test_parser_requires_raw_bytes_and_valid_json(self):
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_bars_page("{}", self.request(), RETRIEVED)
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_bars_page(b"not-json", self.request(), RETRIEVED)


if __name__ == "__main__":
    unittest.main()
