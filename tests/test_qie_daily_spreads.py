import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from _load import load
from test_qie_quote_store import Credentials, NOW, fetch, quotes, store

spread = load("qie-research", "daily_spreads")
cli = load("qie-research", "operator_cli")


class DailySpreadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = store.connect(self.root / "quote-observations.sqlite3")
        self.addCleanup(self.db.close)
        self.modules = dict(quote_store=store, quote_observation=quotes,
                            artifact_io=load("qie-research", "artifact_io"))
        self.day = NOW.date().isoformat()
        self.sessions = {self.day: (NOW.replace(hour=14, minute=30), NOW.replace(hour=21))}

    def capture(self, at, event, receipt, ask=100.1):
        def sender(*args):
            row = dict(t=event.isoformat(), bp=100, ap=ask, bs=3, **{"as": 4})
            return fetch.HttpResponse(200, json.dumps({"quotes": {"SPY": row}}).encode())
        doc = quotes.capture(Credentials(), sender, at, receipt_clock=lambda: receipt)
        store.append(self.db, doc)
        return doc

    def read(self):
        return spread.rebuild(self.root, self.sessions, self.modules, cli._timestamp)[self.day]

    def test_receipt_spread_replay_and_asof(self):
        def at(n):
            return NOW + dt.timedelta(seconds=n)
        first = self.capture(at(0), at(1), at(2))
        self.assertEqual(first["captured_at"], at(2).isoformat())
        self.assertEqual(first["requested_at"], at(0).isoformat())
        self.capture(at(3), at(1), at(4))
        self.capture(at(5), at(5), at(6), 100.2)
        self.capture(at(7), at(-35), at(8))
        future = self.capture(at(9), at(11), at(10))
        path = self.root / "snapshot.json"
        quotes.publish(path, future)
        self.assertFalse(quotes.snapshot(path, at(12))["items"][0]["fresh"])
        report = self.read()
        row = report["SPY"]
        self.assertEqual(row["distinct"], 2)
        self.assertEqual(row["spread_bps"], "14.9875")
        self.assertEqual(row["reasons"], dict(DUPLICATE=1, FUTURE=1, STALE=1))
        self.assertIsNone(report["QQQ"]["quote_hash"])
        self.assertIsNone(report["QQQ"]["spread_bps"])
        self.capture(at(86400), at(86400), at(86400))
        self.assertEqual(self.read(), report)

    def test_ledger_tampering_and_clock_regression_block(self):
        with self.assertRaises(quotes.QuoteObservationError):
            self.capture(NOW, NOW, NOW - dt.timedelta(seconds=1))
        self.capture(NOW, NOW, NOW)
        with self.db:
            self.db.execute("UPDATE quote_observations SET event_hash='bad'")
        with self.assertRaises(store.QuoteStoreError):
            self.read()

    def test_rehashed_false_spread_blocked(self):
        doc = self.capture(NOW, NOW, NOW)
        doc["captured_at"] = (NOW + dt.timedelta(seconds=1)).isoformat()
        doc["items"][0]["spread_bps"] = "0.001"
        doc.pop("content_hash")
        doc["content_hash"] = quotes._hash(doc)
        store.append(self.db, doc)
        with self.assertRaisesRegex(ValueError, "bid/ask"):
            self.read()
