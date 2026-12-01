import datetime
import unittest

from _load import load


stream = load("qie-paper", "stream_supervisor")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def ready():
    state = stream.begin_connect(stream.INITIAL_STATE, NOW)
    state = stream.authenticated(state, NOW)
    return stream.subscribed(state, ("SPY", "AAPL"), NOW)


class StreamSupervisorTests(unittest.TestCase):
    def test_connection_and_contiguous_events_are_healthy(self):
        state = stream.on_event(ready(), "SPY", 10, NOW)
        state = stream.on_event(state, "SPY", 11, NOW)
        self.assertEqual(state.connection, stream.ConnectionState.SUBSCRIBED)
        self.assertEqual(state.open_gaps, ())

    def test_gap_degrades_until_explicitly_closed(self):
        state = stream.on_event(ready(), "SPY", 10, NOW)
        state = stream.on_event(state, "SPY", 13, NOW)
        self.assertEqual(state.connection, stream.ConnectionState.DEGRADED)
        self.assertEqual(state.open_gaps, (("SPY", 11, 12),))
        state = stream.close_gap(state, "SPY", 11, 12)
        self.assertEqual(state.connection, stream.ConnectionState.SUBSCRIBED)

    def test_duplicate_silence_and_reconnect_backoff(self):
        state = stream.on_event(ready(), "SPY", 10, NOW)
        with self.assertRaises(stream.StreamError):
            stream.on_event(state, "SPY", 10, NOW)
        degraded = stream.heartbeat_check(state, NOW + datetime.timedelta(seconds=11))
        self.assertEqual(degraded.connection, stream.ConnectionState.DEGRADED)
        disconnected = stream.disconnected(degraded, NOW)
        self.assertEqual(disconnected.reconnect_attempt, 1)
        self.assertEqual(disconnected.next_reconnect_at, NOW + datetime.timedelta(seconds=2))


if __name__ == "__main__":
    unittest.main()
