import datetime
import contextlib
import json
import os
import tempfile
import time
import unittest

from _load import load


UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, 3, tzinfo=UTC)


@contextlib.contextmanager
def temporary_runtime():
    temporary = tempfile.TemporaryDirectory()
    try:
        yield temporary.name
    finally:
        # Windows can retain a just-closed SQLite WAL handle briefly. Keep the
        # assertion strict while allowing that handle to finish closing.
        for attempt in range(20):
            try:
                temporary.cleanup()
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.1)


def bar(minute):
    return {"T": "b", "S": "SPY", "t": "2026-12-01T15:%02d:00Z" % minute,
            "o": 100, "h": 101, "l": 99, "c": 100.5, "v": 1000, "n": 50, "vw": 100.2}


class FixtureSocket:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.actions = []

    def recv(self):
        return json.dumps(next(self.frames))

    def send(self, value):
        self.actions.append(json.loads(value)["action"])

    def recv_stream(self, stopped):
        frame = next(self.frames, None)
        if frame is not None:
            return json.dumps(frame)
        while not stopped():
            time.sleep(0.005)
        return None

    def close(self):
        pass


class StreamServiceTests(unittest.TestCase):
    def test_incomplete_historical_bar_keeps_stream_connected_and_retries(self):
        modules = {name: load("qie-paper", name) for name in (
            "stream_service", "stream_health", "stream_runtime", "stream_supervisor",
            "alpaca_stream", "config",
        )}
        modules.update({name: load("qie-research", name) for name in (
            "alpaca_minute", "alpaca_fetch",
        )})
        market = FixtureSocket([
            [{"T": "success", "msg": "connected"}],
            [{"T": "success", "msg": "authenticated"}],
            [{"T": "subscription", "bars": ["SPY"]}],
            [bar(0)], [bar(2)], [bar(3)],
        ])
        trade = FixtureSocket([
            {"stream": "authorization", "data": {"status": "authorized"}},
            {"stream": "listening", "data": {"streams": ["trade_updates"]}},
        ])
        calls = []

        def historical(method, url, headers, body, timeout):
            calls.append(method)
            payload = {"bars": None if len(calls) == 1 else [bar(1)]}
            return modules["alpaca_fetch"].HttpResponse(200, json.dumps(payload).encode())

        with temporary_runtime() as root:
            result = modules["stream_service"].run(
                modules["config"].Credentials("fixture", "fixture"), ("SPY",),
                root, 0.75, modules, NOW - datetime.timedelta(hours=1),
                NOW + datetime.timedelta(hours=1),
                socket_factory=lambda url: market if "/iex" in url else trade,
                now_fn=lambda: NOW + datetime.timedelta(minutes=2),
                historical_sender=historical,
            )
            db = modules["stream_health"].connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                failures = db.execute(
                    "SELECT COUNT(*) FROM stream_events WHERE event_type='MARKET_FAILURE'",
                ).fetchone()[0]
                self.assertEqual(failures, 0)
                self.assertEqual(modules["stream_health"].verify(db)[1] > 0, True)
            finally:
                db.close()
        self.assertEqual(calls, ["GET", "GET"])
        self.assertEqual(result.open_gaps, ())
        self.assertEqual(result.bar_count, 4)

    def test_unavailable_historical_bar_remains_open_without_reconnect(self):
        modules = {name: load("qie-paper", name) for name in (
            "stream_service", "stream_health", "stream_runtime", "stream_supervisor",
            "alpaca_stream", "config",
        )}
        modules.update({name: load("qie-research", name) for name in (
            "alpaca_minute", "alpaca_fetch",
        )})
        market = FixtureSocket([
            [{"T": "success", "msg": "connected"}],
            [{"T": "success", "msg": "authenticated"}],
            [{"T": "subscription", "bars": ["SPY"]}],
            [bar(0)], [bar(2)], [bar(3)],
        ])
        trade = FixtureSocket([
            {"stream": "authorization", "data": {"status": "authorized"}},
            {"stream": "listening", "data": {"streams": ["trade_updates"]}},
        ])

        def historical(method, url, headers, body, timeout):
            self.assertEqual(method, "GET")
            return modules["alpaca_fetch"].HttpResponse(200, b'{"bars":null}')

        with temporary_runtime() as root:
            result = modules["stream_service"].run(
                modules["config"].Credentials("fixture", "fixture"), ("SPY",),
                root, 0.75, modules, NOW - datetime.timedelta(hours=1),
                NOW + datetime.timedelta(hours=1),
                socket_factory=lambda url: market if "/iex" in url else trade,
                now_fn=lambda: NOW + datetime.timedelta(minutes=2),
                historical_sender=historical,
            )
            db = modules["stream_health"].connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                failures = db.execute(
                    "SELECT COUNT(*) FROM stream_events WHERE event_type='MARKET_FAILURE'",
                ).fetchone()[0]
                self.assertEqual(failures, 0)
                self.assertEqual(len(health_gaps := modules["stream_health"].open_gaps(
                    db, NOW)), 1)
                self.assertFalse(modules["stream_health"].gaps_closed(
                    db, tuple(health_gaps)))
            finally:
                db.close()
        self.assertEqual(result.status, "DEGRADED")
        self.assertEqual(len(result.open_gaps), 1)

    def test_authentication_repair_and_stop_are_readable_from_persisted_state(self):
        modules = {name: load("qie-paper", name) for name in (
            "stream_service", "stream_health", "stream_runtime", "stream_supervisor",
            "alpaca_stream", "config",
        )}
        modules.update({name: load("qie-research", name) for name in (
            "alpaca_minute", "alpaca_fetch",
        )})
        market = FixtureSocket([
            [{"T": "success", "msg": "connected"}],
            [{"T": "success", "msg": "authenticated"}],
            [{"T": "subscription", "bars": ["SPY"]}],
            [bar(0)], [bar(2)],
        ])
        trade = FixtureSocket([
            {"stream": "authorization", "data": {"status": "authorized"}},
            {"stream": "listening", "data": {"streams": ["trade_updates"]}},
        ])
        methods = []

        def historical(method, url, headers, body, timeout):
            methods.append(method)
            self.assertIn("end=2026-12-01T15%3A01%3A00Z", url)
            return modules["alpaca_fetch"].HttpResponse(
                200, json.dumps({"bars": [bar(1)]}).encode(),
            )

        with temporary_runtime() as root:
            result = modules["stream_service"].run(
                modules["config"].Credentials("fixture", "fixture"), ("SPY",),
                root, 0.75, modules, NOW - datetime.timedelta(hours=1),
                NOW + datetime.timedelta(hours=1),
                socket_factory=lambda url: market if "/iex" in url else trade,
                now_fn=lambda: NOW, historical_sender=historical,
            )
            health = modules["stream_health"]
            db = health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                self.assertEqual(health.health(db, NOW).status, "DEGRADED")
                self.assertGreaterEqual(health.verify(db)[1], 10)
            finally:
                db.close()
        self.assertEqual((result.status, result.open_gaps, result.bar_count),
                         ("HEALTHY", (), 3))
        self.assertEqual(methods, ["GET"])
        self.assertEqual(market.actions, ["auth", "subscribe"])
        self.assertEqual(trade.actions, ["auth", "listen"])
