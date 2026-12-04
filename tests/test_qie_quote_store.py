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
