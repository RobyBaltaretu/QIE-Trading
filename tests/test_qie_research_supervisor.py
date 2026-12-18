import datetime
import os
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from _load import load


supervisor = load("qie-paper", "research_supervisor")
registry = load("qie-paper", "readiness_registry")
artifacts = load("qie-research", "artifact_io")
market_clock = load("qie-research", "market_clock")
alpaca_calendar = load("qie-research", "alpaca_calendar")
availability_store = load("qie-research", "availability_store")
availability_probe = load("qie-research", "availability_probe")
stream_health = load("qie-paper", "stream_health")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
MODULES = {"readiness_registry": registry, "artifact_io": artifacts,
           "market_clock": market_clock, "availability_store": availability_store,
           "availability_probe": availability_probe, "stream_health": stream_health}


class ResearchSupervisorTests(unittest.TestCase):
    def test_listing_observer_reuses_existing_day_and_bounds_retries(self):
        opened = NOW + datetime.timedelta(hours=2)
        upcoming = (opened, opened + datetime.timedelta(hours=6))
        for pinned, failure, count in ((True, False, 0), (False, False, 1), (False, True, 3)):
            with self.subTest(pinned=pinned, failure=failure), tempfile.TemporaryDirectory() as root:
                history = mock.Mock()
                history.has_day.return_value = pinned
                if failure:
                    history.collect.side_effect = TimeoutError("private detail")
                stop = mock.Mock()
                minute = [0]
                stop.is_set.side_effect = lambda: minute[0] > 65
                stop.wait.side_effect = lambda seconds: minute.__setitem__(0, minute[0] + 1)
                clock = lambda: NOW + datetime.timedelta(minutes=minute[0])
                with mock.patch.object(supervisor, "calendar_window", return_value=(None, upcoming)):
                    supervisor.observe_listings(stop, root, root, "unused",
                                                dict(MODULES, listing_history=history), clock)
                self.assertEqual(history.collect.call_count, count)
                self.assertEqual(history.as_of.call_count, 0 if failure else 1)
                with open(os.path.join(root, "listing-observer.json"), encoding="utf8") as source:
                    state = source.read()
                self.assertIn("LISTINGS_FAILED" if failure else "LISTINGS_CAPTURED", state)
                self.assertNotIn("private detail", state)

    def test_listing_observer_skips_missing_or_imminent_session(self):
        history = mock.Mock()
        stop = mock.Mock()
        stop.is_set.side_effect = (False, False, True)
        with mock.patch.object(supervisor, "calendar_window", side_effect=[
                (None, None), (None, (NOW + datetime.timedelta(minutes=5), NOW))]):
            supervisor.observe_listings(stop, "unused", "unused", "unused",
                                        dict(MODULES, listing_history=history), lambda: NOW)
        history.collect.assert_not_called()

    def test_denied_state_replace_preserves_last_state_and_worker_progress(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "supervisor.json")
            self.assertTrue(supervisor._write(path, "WAITING_FOR_SESSION", NOW))
            with mock.patch.object(supervisor.os, "replace", side_effect=PermissionError), \
                    mock.patch.object(supervisor.time, "sleep"):
                self.assertFalse(supervisor._write(path, "STREAM_ACTIVE", NOW))
            self.assertEqual(supervisor._state(path, NOW)["state"],
                             "WAITING_FOR_SESSION")

    def test_calendar_requires_registered_hash_valid_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            runtime = os.path.join(root, "runtime")
            os.makedirs(runtime)
            self.assertEqual(supervisor.calendar_window(runtime, MODULES, NOW),
                             (None, None))
            artifact = artifacts.persist(os.path.join(root, "evidence"), "calendar", {
                "schema_version": market_clock.CALENDAR_SCHEMA,
                "sessions": [
                    {"open_at": (NOW - datetime.timedelta(minutes=30)).isoformat(),
                     "close_at": (NOW + datetime.timedelta(hours=6)).isoformat()},
                    {"open_at": (NOW + datetime.timedelta(days=1)).isoformat(),
                     "close_at": (NOW + datetime.timedelta(days=1, hours=6)).isoformat()},
                ],
            })
            conn = registry.connect(os.path.join(runtime, "readiness.sqlite3"))
            try:
                registry.record(conn, "CALENDAR", "VERIFIED",
                                artifact["content_hash"], artifact["path"], NOW)
            finally:
                conn.close()
            current, following = supervisor.calendar_window(runtime, MODULES, NOW)
            self.assertEqual(current[1], NOW + datetime.timedelta(hours=6))
            self.assertEqual(following[0], NOW + datetime.timedelta(days=1))
            with open(artifact["path"], "ab") as target:
                target.write(b"tampered")
            self.assertEqual(supervisor.calendar_window(runtime, MODULES, NOW),
                             (None, None))

    def test_snapshot_does_not_infer_availability_or_stream_health(self):
        with tempfile.TemporaryDirectory() as root:
            runtime = os.path.join(root, "runtime")
            evidence = os.path.join(root, "evidence")
            os.makedirs(runtime)
            supervisor._write(os.path.join(runtime, "research-supervisor.json"),
                              "WAITING_FOR_CALENDAR", NOW)
            value = supervisor.snapshot(runtime, evidence, MODULES, NOW)
            self.assertEqual(value["availability"]["observation_count"], 0)
            self.assertEqual(len(value["availability"]["by_symbol"]), 5)
            self.assertEqual(value["stream"]["status"], "NOT_OBSERVED")
            self.assertFalse(value["calendar"]["open_now"])
            self.assertTrue(value["supervisor"]["fresh"])
            self.assertEqual(value["collector"]["state"], "NOT_RUNNING")
            self.assertFalse(supervisor._state(
                os.path.join(runtime, "research-supervisor.json"),
                NOW + datetime.timedelta(minutes=3))["fresh"])

    def test_stream_progress_keeps_prior_day_unresolved_gaps_visible(self):
        with tempfile.TemporaryDirectory() as root:
            connection = stream_health.connect(os.path.join(root, "stream-health.sqlite3"))
            try:
                protocol = load("qie-paper", "alpaca_stream")
                def bar(minute):
                    return protocol.MinuteBar(
                        "SPY", NOW.replace(minute=minute), "100", "101", "99",
                        "100.5", "1000", 50, "100.2")
                stream_health.record_bar(connection, bar(0), NOW)
                stream_health.record_bar(connection, bar(2), NOW)
            finally:
                connection.close()
            progress = supervisor._stream_progress(
                root, {"stream_health": stream_health}, NOW + datetime.timedelta(days=1))
            self.assertEqual(progress["open_gap_count"], 0)
            self.assertEqual(progress["unresolved_gap_count_total"], 1)

    def test_collector_observes_each_symbol_and_persists_separately(self):
        stop = threading.Event()
        started = []
        lock = threading.Lock()
        current = datetime.datetime.now(UTC)

        def fake_observe(symbol, start, *unused, **unused_options):
            with lock:
                started.append(symbol)
                if len(started) == len(supervisor.SYMBOLS):
                    stop.set()
            end = start + datetime.timedelta(minutes=5)
            return availability_probe.AvailabilityObservation(
                symbol, start, 300, end - datetime.timedelta(seconds=1),
                end + datetime.timedelta(seconds=1),
                end + datetime.timedelta(seconds=2),
                "a" * 64, "b" * 64, "c" * 64)

        modules = {**MODULES,
                   "availability_collector": SimpleNamespace(
                       next_five_minute_event_start=lambda now: now + datetime.timedelta(
                           milliseconds=10), observe=fake_observe),
                   "alpaca_fetch": SimpleNamespace(urllib_sender=lambda *unused: None),
                   "alpaca_adapter": object()}
        with tempfile.TemporaryDirectory() as root:
            runtime = os.path.join(root, "runtime")
            evidence = os.path.join(root, "evidence")
            supervisor._collect_availability(
                stop, runtime, evidence, "paper", modules,
                current - datetime.timedelta(minutes=1),
                current + datetime.timedelta(minutes=30))
            self.assertEqual(set(started), set(supervisor.SYMBOLS))
            progress = supervisor._availability_progress(evidence, modules)
            self.assertEqual(progress["observation_count"], 5)
            self.assertEqual([row["observations"] for row in progress["by_symbol"]],
                             [1, 1, 1, 1, 1])
            self.assertEqual(progress["status"], "INSUFFICIENT_EVIDENCE")

    def test_collector_pause_preserves_each_symbol_failure_class(self):
        class NoWaitStop:
            @staticmethod
            def is_set():
                return False

            @staticmethod
            def wait(unused_seconds):
                return False

        def unavailable(symbol, *unused, **unused_options):
            if symbol == "SPY":
                raise TimeoutError("private detail must not be persisted")
            raise ValueError("different private detail")

        modules = {**MODULES,
                   "availability_collector": SimpleNamespace(
                       next_five_minute_event_start=lambda now: now, observe=unavailable),
                   "alpaca_fetch": SimpleNamespace(urllib_sender=lambda *unused: None),
                   "alpaca_adapter": object()}
        with tempfile.TemporaryDirectory() as root:
            runtime = os.path.join(root, "runtime")
            evidence = os.path.join(root, "evidence")
            now = datetime.datetime.now(UTC)
            supervisor._collect_availability(
                NoWaitStop(), runtime, evidence, "paper", modules,
                now - datetime.timedelta(minutes=1),
                now + datetime.timedelta(minutes=30))
            path = os.path.join(runtime, "availability-collector.json")
            state = supervisor._state(path, datetime.datetime.now(UTC))
            self.assertEqual(state["state"], "AVAILABILITY_PAUSED")
            self.assertEqual(state["symbol_failures"]["SPY"],
                             {"count": 3, "error_class": "TimeoutError"})
            self.assertEqual(state["symbol_failures"]["QQQ"],
                             {"count": 3, "error_class": "ValueError"})
            with open(path, encoding="utf-8") as source:
                self.assertNotIn("private detail", source.read())

    def test_closed_session_never_starts_network_stream(self):
        stop = threading.Event()
        with tempfile.TemporaryDirectory() as root:
            with mock.patch.object(supervisor, "calendar_window",
                                   return_value=(None, (NOW, NOW + datetime.timedelta(hours=6)))):
                with mock.patch.object(stop, "wait", side_effect=lambda unused: stop.set()):
                    supervisor.observe_forever(
                        stop, root, root, "unused",
                        {"stream_service": mock.Mock(), "secret_store": mock.Mock()})
            status = supervisor._state(
                os.path.join(root, "research-supervisor.json"),
                datetime.datetime.now(UTC))
            self.assertEqual(status["state"], "WAITING_FOR_SESSION")

    def test_calendar_refresh_uses_get_and_registers_hash_bound_artifact(self):
        calls = []

        class FakeClient:
            urllib_sender = staticmethod(lambda *unused: None)

            @staticmethod
            def calendar_request(start, end):
                return SimpleNamespace(method="GET", start=start, end=end)

            @staticmethod
            def execute(config, credentials, request, sender):
                calls.append((config.mode, credentials, request.method, request.start,
                              request.end, sender))
                return SimpleNamespace(payload=[
                    {"date": "2026-12-03", "open": "09:30", "close": "16:00"},
                    {"date": "2026-12-04", "open": "09:30", "close": "16:00"},
                ], response_hash="a" * 64)

        class FakeSecretStore:
            @staticmethod
            def load(path, unused_type):
                return "paper-only"

        modules = {**MODULES, "alpaca_client": FakeClient,
                   "alpaca_calendar": alpaca_calendar,
                   "secret_store": FakeSecretStore,
                   "config": SimpleNamespace(
                       Credentials=object,
                       research_network_config=lambda enabled: SimpleNamespace(
                           mode="RESEARCH_ONLY", network_enabled=enabled))}
        with tempfile.TemporaryDirectory() as root:
            runtime = os.path.join(root, "runtime")
            os.makedirs(runtime)
            count = supervisor.refresh_calendar(
                runtime, os.path.join(root, "evidence"), "unused", modules, NOW)
            self.assertEqual(count, 2)
            self.assertEqual(calls[0][0:3], ("RESEARCH_ONLY", "paper-only", "GET"))
            current, following = supervisor.calendar_window(runtime, modules, NOW)
            self.assertIsNotNone(current)
            self.assertEqual(following[0].date().isoformat(), "2026-12-04")

    def test_fx_refresh_registers_verified_evidence_and_respects_age(self):
        calls = []

        class FakeEcb:
            urllib_sender = staticmethod(lambda *unused: None)
            MAX_AGE = datetime.timedelta(hours=96)

            @staticmethod
            def fetch(sender, clock):
                calls.append(sender)
                return {"source_url": "https://www.ecb.europa.eu/test.xml",
                        "retrieved_at": clock().isoformat(),
                        "response_hash": "a" * 64,
                        "rates": [{"event_at": NOW.isoformat(),
                                   "quote_per_base": "0.9"}]}

            @staticmethod
            def rate_at(snapshot, now):
                return SimpleNamespace(event_at=now - datetime.timedelta(days=1))

        with tempfile.TemporaryDirectory() as root:
            runtime = os.path.join(root, "runtime")
            evidence = os.path.join(root, "evidence")
            os.makedirs(runtime)
            modules = {**MODULES, "ecb_fx": FakeEcb}
            self.assertTrue(supervisor.fx_due(runtime, modules, NOW))
            supervisor.refresh_fx(runtime, evidence, modules, NOW)
            self.assertEqual(len(calls), 1)
            connection = registry.connect(os.path.join(runtime, "readiness.sqlite3"))
            try:
                item = registry.latest(connection, NOW)["FX"]
            finally:
                connection.close()
            self.assertTrue(item["valid"])
            self.assertEqual(item["status"], "VERIFIED")
            self.assertEqual(item["expires_at"],
                             (NOW + datetime.timedelta(hours=72)).isoformat())
            connection = registry.connect(os.path.join(runtime, "readiness.sqlite3"))
            try:
                self.assertFalse(registry.latest(
                    connection, NOW + datetime.timedelta(hours=73))["FX"]["valid"])
            finally:
                connection.close()
            self.assertFalse(supervisor.fx_due(runtime, modules, NOW))
            self.assertTrue(supervisor.fx_due(
                runtime, modules, NOW + datetime.timedelta(hours=24)))


if __name__ == "__main__":
    unittest.main()
