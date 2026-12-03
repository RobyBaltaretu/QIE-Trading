import datetime
import json
import os
import tempfile
import unittest
import urllib.parse

from _load import load


chart = load("qie-paper", "chart_history")
fetch = load("qie-research", "alpaca_fetch")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 3, 17, tzinfo=UTC)


class Credentials:
    def headers(self):
        return {"APCA-API-KEY-ID": "fixture", "APCA-API-SECRET-KEY": "private"}


def bar(timestamp):
    return {"t": timestamp, "o": 100, "h": 102, "l": 99,
            "c": 101, "v": 1000, "n": 30, "vw": 100.5}


class ChartHistoryTests(unittest.TestCase):
    def test_pagination_reaches_every_symbol_and_cache_projects_safely(self):
        calls = []

        def sender(method, url, headers, body, timeout):
            self.assertEqual(method, "GET")
            self.assertIsNone(body)
            self.assertEqual(urllib.parse.urlparse(url).hostname, "data.alpaca.markets")
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(query["feed"], ["iex"])
            self.assertEqual(query["adjustment"], ["raw"])
            self.assertNotIn("private", url)
            calls.append(query)
            if query["timeframe"] == ["5Min"]:
                if "page_token" not in query:
                    payload = {"bars": {"AAPL": [bar("2026-12-02T15:00:00Z")]},
                               "next_page_token": "next-page"}
                else:
                    self.assertEqual(query["page_token"], ["next-page"])
                    payload = {"bars": {symbol: [bar("2026-12-02T15:00:00Z")]
                                        for symbol in chart.SYMBOLS if symbol != "AAPL"},
                               "next_page_token": None}
            else:
                payload = {"bars": {symbol: [bar("2026-12-01T05:00:00Z")]
                                    for symbol in chart.SYMBOLS},
                           "next_page_token": None}
            return fetch.HttpResponse(200, json.dumps(payload).encode())

        document = chart.capture(Credentials(), sender, NOW)
        self.assertEqual(len(calls), 3)
        self.assertEqual({symbol: len(rows) for symbol, rows in
                          document["series"]["5Min"]["bars"].items()},
                         {symbol: 1 for symbol in chart.SYMBOLS})
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "chart.json")
            chart.publish(path, document)
            self.assertEqual(chart.project(path, "SPY", "5Min")["bar_count"], 1)
            self.assertEqual(len(chart.summary(path)["items"]), 5)
            with open(path, "rb") as source:
                self.assertNotIn(b"private", source.read())
            chart.record_failure(path, NOW + datetime.timedelta(minutes=1))
            self.assertEqual(chart.project(path, "SPY", "5Min")["bar_count"], 1)
            self.assertIsNotNone(chart.summary(path)["last_error_at"])

    def test_duplicates_invalid_requests_and_corruption_fail_closed(self):
        def duplicate_sender(method, url, headers, body, timeout):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            token = query.get("page_token")
            payload = {"bars": {"SPY": [bar("2026-12-02T15:00:00Z")]},
                       "next_page_token": None if token else "next-page"}
            return fetch.HttpResponse(200, json.dumps(payload).encode())

        with self.assertRaises(chart.ChartHistoryError):
            chart.fetch_series(chart.SYMBOLS, "5Min", NOW-datetime.timedelta(days=2),
                               NOW-datetime.timedelta(minutes=20), Credentials(),
                               duplicate_sender)
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "chart.json")
            with self.assertRaises(ValueError):
                chart.project(path, "INVALID", "5Min")
            self.assertFalse(chart.project(path, "SPY", "5Min")["available"])
            with open(path, "w", encoding="utf-8") as target:
                target.write('{"schema_version":"qie.chart-history.v1"}')
            with self.assertRaises(chart.ChartHistoryError):
                chart.project(path, "SPY", "5Min")


if __name__ == "__main__":
    unittest.main()
