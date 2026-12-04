import datetime
import json
import os
import tempfile
import unittest

from _load import load


store = load("qie-paper", "quote_store")
quotes = load("qie-paper", "quote_observation")
fetch = load("qie-research", "alpaca_fetch")
NOW = datetime.datetime(2026, 12, 4, 15, 0, tzinfo=datetime.timezone.utc)


class Credentials:
    def headers(self):
        return {"APCA-API-KEY-ID": "fixture", "APCA-API-SECRET-KEY": "private"}


def sender(method, url, headers, body, timeout):
    return fetch.HttpResponse(200, json.dumps({"quotes": {
        "SPY": {"t": "2026-12-04T14:59:55Z", "bp": 100, "ap": 100.1,
                "bs": 5, "as": 6},
    }}).encode())


class QuoteStoreTests(unittest.TestCase):
    def test_analysis_excludes_closed_stale_and_duplicate_quotes(self):
        session = (NOW.replace(hour=14, minute=30), NOW.replace(hour=21))

        def capture(at, quoted, ask):
            def dynamic_sender(method, url, headers, body, timeout):
                return fetch.HttpResponse(200, json.dumps({"quotes": {
                    "SPY": {"t": quoted.isoformat(), "bp": 100, "ap": ask,
                            "bs": 5, "as": 6},
                }}).encode())
            return quotes.capture(Credentials(), dynamic_sender, at)

        with tempfile.TemporaryDirectory() as root:
            connection = store.connect(os.path.join(root, "quotes.sqlite3"))
            try:
                for document in (
                    capture(NOW.replace(hour=13), NOW.replace(hour=12), 100.1),
                    capture(NOW, NOW - datetime.timedelta(seconds=5), 100.1),
                    capture(NOW + datetime.timedelta(seconds=10),
                            NOW - datetime.timedelta(seconds=5), 100.1),
                    capture(NOW + datetime.timedelta(seconds=60), NOW, 100.1),
                    capture(NOW + datetime.timedelta(seconds=120),
                            NOW + datetime.timedelta(seconds=115), 100.2),
                ):
                    store.append(connection, document)
                report = store.analyze(connection, (session,),
                                       NOW + datetime.timedelta(seconds=130))
                spy = report["by_symbol"][0]
                self.assertEqual(report["status"], "INSUFFICIENT_SAMPLE")
                self.assertEqual(report["ledger_events"], 5)
                self.assertEqual(spy["valid_distinct_quotes"], 2)
                self.assertEqual(spy["regular_sessions"], 1)
                self.assertEqual(spy["duplicate_timestamps"], 1)
                self.assertEqual(spy["stale_in_session"], 1)
                self.assertEqual(spy["outside_session_captures"], 1)
                self.assertEqual(spy["spread_bps_p50"], "9.9950")
                self.assertEqual(spy["spread_bps_p95"], "19.9800")
                self.assertFalse(spy["review_sample_ready"])
            finally:
                connection.close()

    def test_append_verify_reject_tampering_and_duplicate_time(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "quotes.sqlite3")
            connection = store.connect(path)
            try:
                first = quotes.capture(Credentials(), sender, NOW)
                first_head = store.append(connection, first)
                second = quotes.capture(Credentials(), sender,
                                        NOW + datetime.timedelta(seconds=15))
                second_head = store.append(connection, second)
                self.assertNotEqual(first_head, second_head)
                self.assertEqual(store.verify(connection), (second_head, 2))
                with self.assertRaises(store.QuoteStoreError):
                    store.append(connection, second)
                row = connection.execute(
                    "SELECT document_json FROM quote_observations WHERE sequence=1"
                ).fetchone()
                self.assertNotIn("private", row[0])
                connection.execute(
                    "UPDATE quote_observations SET document_json=? WHERE sequence=1",
                    (row[0].replace('"bid":"100"', '"bid":"101"'),))
                with self.assertRaises(store.QuoteStoreError):
                    store.verify(connection)
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
