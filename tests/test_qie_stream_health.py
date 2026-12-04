import datetime
import os
import tempfile
import unittest

from _load import load


health = load("qie-paper", "stream_health")
protocol = load("qie-paper", "alpaca_stream")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def bar(minute):
    return protocol.MinuteBar(
        "SPY", NOW + datetime.timedelta(minutes=minute),
        "100", "101", "99", "100.5", "1000", 50, "100.2",
    )


class StreamHealthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = health.connect(os.path.join(self.temp.name, "health.sqlite3"))

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def test_gap_is_persisted_repaired_and_health_is_verifiable(self):
        health.record_component(self.connection, "MARKET_SUBSCRIBED", NOW, {})
        health.record_component(self.connection, "TRADE_LISTENING", NOW, {})
        self.assertEqual(health.record_bar(self.connection, bar(0), NOW), ())
        gaps = health.record_bar(self.connection, bar(2), NOW + datetime.timedelta(seconds=1))
        expected = int((NOW + datetime.timedelta(minutes=1)).timestamp() // 60)
        self.assertEqual(gaps, (health.Gap("SPY", expected, expected),))
        self.assertEqual(health.health(self.connection, NOW + datetime.timedelta(seconds=2)).status,
                         "DEGRADED")
        health.repair_gap(self.connection, gaps[0], (bar(1),), NOW + datetime.timedelta(seconds=2))
        result = health.health(self.connection, NOW + datetime.timedelta(seconds=3))
        self.assertEqual((result.status, result.open_gaps, result.bar_count),
                         ("HEALTHY", (), 3))
        self.assertEqual(health.verify(self.connection)[1], 5)
        health.record_component(self.connection, "TRADE_STOPPED", NOW + datetime.timedelta(seconds=3))
        self.assertEqual(health.health(self.connection, NOW + datetime.timedelta(seconds=3)).status,
                         "DEGRADED")

    def test_event_tampering_is_detected(self):
        health.record_component(self.connection, "MARKET_SUBSCRIBED", NOW, {})
        self.connection.execute(
            "UPDATE stream_events SET payload_json='{\"tampered\":true}' WHERE sequence=1",
        )
        self.connection.commit()
        with self.assertRaises(health.StreamHealthError):
            health.health(self.connection, NOW)

    def test_partial_iex_repair_splits_gap_and_keeps_uncovered_minutes_open(self):
        health.record_bar(self.connection, bar(0), NOW)
        original = health.record_bar(self.connection, bar(6), NOW)[0]
        remaining = health.repair_partial_gap(
            self.connection, original, (bar(2), bar(4)),
            NOW + datetime.timedelta(seconds=1))
        self.assertEqual([(item.first_minute - original.first_minute,
                           item.last_minute - original.first_minute)
                          for item in remaining], [(0, 0), (2, 2), (4, 4)])
        self.assertEqual(health.all_open_gaps(self.connection), remaining)
        self.assertEqual(health.verify(self.connection)[1], 3)
        self.assertEqual(self.connection.execute(
            "SELECT status FROM stream_gaps WHERE symbol=? AND first_minute=? "
            "AND last_minute=?",
            (original.symbol, original.first_minute, original.last_minute)
        ).fetchone()[0], "SPLIT")
        for child, value in zip(remaining, (1, 3, 5)):
            health.repair_gap(self.connection, child, (bar(value),),
                              NOW + datetime.timedelta(seconds=2))
        self.assertEqual(health.all_open_gaps(self.connection), ())
        self.assertEqual(health.verify(self.connection)[1], 6)

    def test_bar_projection_tampering_is_detected(self):
        health.record_bar(self.connection, bar(0), NOW)
        self.connection.execute("UPDATE minute_bars SET bar_json='{}'")
        self.connection.commit()
        with self.assertRaises(health.StreamHealthError):
            health.health(self.connection, NOW)


if __name__ == "__main__":
    unittest.main()
