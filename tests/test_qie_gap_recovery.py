import datetime
import json
import os
import tempfile
import unittest

from _load import load


UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, 3, tzinfo=UTC)


class GapRecoveryTests(unittest.TestCase):
    def test_partial_get_repair_preserves_uncovered_minute(self):
        modules = {name: load("qie-paper", name) for name in (
            "gap_recovery", "stream_health", "alpaca_stream", "config",
        )}
        modules.update({name: load("qie-research", name) for name in (
            "alpaca_minute", "alpaca_fetch",
        )})
        health = modules["stream_health"]
        protocol = modules["alpaca_stream"]
        with tempfile.TemporaryDirectory() as root:
            db = health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                for minute in (0, 4):
                    health.record_bar(db, protocol.MinuteBar(
                        "SPY", NOW.replace(minute=minute), "100", "101", "99",
                        "100.5", "1000", 50, "100.2"), NOW)
            finally:
                db.close()

            def sender(method, url, headers, body, timeout):
                self.assertEqual(method, "GET")
                return modules["alpaca_fetch"].HttpResponse(200, json.dumps({
                    "bars": [{"t": "2026-12-01T15:0%d:00Z" % minute,
                              "o": 100, "h": 101, "l": 99, "c": 100.5,
                              "v": 1000, "n": 50, "vw": 100.2}
                             for minute in (1, 3)],
                    "next_page_token": None,
                }).encode())

            result = modules["gap_recovery"].recover(
                root, modules["config"].Credentials("id", "secret"), modules,
                sender=sender, now_fn=lambda: NOW)
            self.assertEqual(len(result["partially_repaired"]), 1)
            self.assertEqual(result["partially_repaired"][0]["bars"], 2)
            self.assertEqual(result["remaining_open"], 1)
            db = health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                self.assertEqual(health.verify(db)[0], result["ledger_head"])
                self.assertEqual(health.all_open_gaps(db)[0].first_minute,
                                 int(NOW.replace(minute=2).timestamp() // 60))
            finally:
                db.close()

    def test_empty_iex_response_keeps_gap_open_with_explicit_reason(self):
        modules = {name: load("qie-paper", name) for name in (
            "gap_recovery", "stream_health", "alpaca_stream", "config",
        )}
        modules.update({name: load("qie-research", name) for name in (
            "alpaca_minute", "alpaca_fetch",
        )})
        health = modules["stream_health"]
        protocol = modules["alpaca_stream"]
        with tempfile.TemporaryDirectory() as root:
            db = health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                for minute in (0, 2):
                    health.record_bar(db, protocol.MinuteBar(
                        "SPY", NOW.replace(minute=minute), "100", "101", "99",
                        "100.5", "1000", 50, "100.2"), NOW)
            finally:
                db.close()

            def sender(method, url, headers, body, timeout):
                self.assertEqual(method, "GET")
                return modules["alpaca_fetch"].HttpResponse(
                    200, b'{"bars":[],"next_page_token":null}')

            result = modules["gap_recovery"].recover(
                root, modules["config"].Credentials("id", "secret"), modules,
                sender=sender, now_fn=lambda: NOW)
            self.assertEqual(result["repaired"], [])
            self.assertEqual(result["deferred"][0]["reason"],
                             "NO_IEX_BAR_RETURNED")
            self.assertEqual(result["remaining_open"], 1)

    def test_exact_get_only_recovery_preserves_event_chain(self):
        modules = {name: load("qie-paper", name) for name in (
            "gap_recovery", "stream_health", "alpaca_stream", "config",
        )}
        modules.update({name: load("qie-research", name) for name in (
            "alpaca_minute", "alpaca_fetch",
        )})
        health = modules["stream_health"]
        protocol = modules["alpaca_stream"]
        with tempfile.TemporaryDirectory() as root:
            db = health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                def bar(minute):
                    return protocol.MinuteBar(
                        "SPY", NOW.replace(minute=minute), "100", "101", "99",
                        "100.5", "1000", 50, "100.2",
                    )
                health.record_bar(db, bar(0), NOW)
                health.record_bar(db, bar(2), NOW)
            finally:
                db.close()
            methods = []

            def sender(method, url, headers, body, timeout):
                methods.append(method)
                return modules["alpaca_fetch"].HttpResponse(200, json.dumps({
                    "bars": [{"t": "2026-12-01T15:01:00Z", "o": 100, "h": 101,
                              "l": 99, "c": 100.5, "v": 1000, "n": 50,
                              "vw": 100.2}], "next_page_token": None,
                }).encode())

            result = modules["gap_recovery"].recover(
                root, modules["config"].Credentials("id", "secret"), modules,
                sender=sender, now_fn=lambda: NOW,
            )
            self.assertEqual(methods, ["GET"])
            self.assertEqual((len(result["repaired"]), result["remaining_open"]), (1, 0))
            db = health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                self.assertEqual(health.verify(db)[0], result["ledger_head"])
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
