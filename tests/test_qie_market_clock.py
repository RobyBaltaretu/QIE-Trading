import datetime
import unittest

from _load import load


clock = load("qie-research", "market_clock")
UTC = datetime.timezone.utc


def at(hour, minute=0):
    return datetime.datetime(2026, 7, 6, hour, minute, tzinfo=UTC)


def calendar():
    session = clock.SessionRecord("XNYS", "2026-07-06", at(13, 30), at(20), False)
    return clock.build_calendar_snapshot(
        "cal-1", at(10), "test-fixture", "1", "a" * 64, (session,),
    )


def event(sequence=1, **overrides):
    values = {
        "sequence": sequence,
        "symbol": "SPY",
        "feed": "IEX",
        "event_at": at(14),
        "available_at": at(14, 0) + datetime.timedelta(seconds=1),
        "received_at": at(14, 0) + datetime.timedelta(seconds=2),
        "payload_hash": "%064x" % sequence,
    }
    values.update(overrides)
    return clock.StreamEvent(**values)


class MarketClockTests(unittest.TestCase):
    def test_calendar_is_dst_aware_and_classifies_phases(self):
        snapshot = calendar()
        self.assertTrue(clock.validate_calendar(snapshot))
        self.assertEqual(clock.market_phase(snapshot, at(13)), clock.MarketPhase.PRE)
        self.assertEqual(clock.market_phase(snapshot, at(14)), clock.MarketPhase.REGULAR)
        self.assertEqual(clock.market_phase(snapshot, at(21)), clock.MarketPhase.POST)

    def test_winter_session_uses_standard_time(self):
        opened = datetime.datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
        closed = datetime.datetime(2026, 1, 5, 21, 0, tzinfo=UTC)
        session = clock.SessionRecord("XNYS", "2026-01-05", opened, closed, False)
        snapshot = clock.build_calendar_snapshot(
            "winter", opened, "test-fixture", "1", "b" * 64, (session,),
        )
        self.assertEqual(clock.market_phase(snapshot, opened), clock.MarketPhase.REGULAR)

    def test_regular_session_rejects_outside_interval(self):
        self.assertEqual(clock.require_regular_session(calendar(), at(13, 30), at(13, 35)).exchange, "XNYS")
        with self.assertRaises(clock.ClockError) as caught:
            clock.require_regular_session(calendar(), at(13, 25), at(13, 35))
        self.assertEqual(caught.exception.reason, clock.ClockReason.OUTSIDE_REGULAR_HOURS)

    def test_calendar_hash_tamper_is_detected(self):
        tampered = calendar()._replace(sessions_hash="0" * 64)
        with self.assertRaises(clock.ClockError) as caught:
            clock.validate_calendar(tampered)
        self.assertEqual(caught.exception.reason, clock.ClockReason.HASH_MISMATCH)

    def test_stream_batch_accepts_strict_point_in_time_events(self):
        decision = at(14) + datetime.timedelta(seconds=3)
        batch = clock.build_stream_batch("batch-1", decision, "IEX", ("SPY",), (event(),))
        self.assertTrue(clock.validate_stream_batch(batch))

    def test_stream_rejects_reordering_duplicates_staleness_and_wrong_feed(self):
        cases = (
            ((event(2), event(1)), at(14) + datetime.timedelta(seconds=3), clock.ClockReason.STREAM_REORDERED),
            ((event(1), event(1)), at(14) + datetime.timedelta(seconds=3), clock.ClockReason.STREAM_DUPLICATE),
            ((event(received_at=at(14) + datetime.timedelta(seconds=10)),), at(14) + datetime.timedelta(seconds=11), clock.ClockReason.STREAM_STALE),
            ((event(feed="SIP"),), at(14) + datetime.timedelta(seconds=3), clock.ClockReason.FEED_NOT_ALLOWED),
        )
        for events, decision, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(clock.ClockError) as caught:
                    clock.build_stream_batch(
                        "batch-1", decision, "IEX", ("SPY",), events,
                    )
                self.assertEqual(caught.exception.reason, reason)

    def test_stream_rejects_unselected_and_future_events(self):
        with self.assertRaises(clock.ClockError) as caught:
            clock.build_stream_batch(
                "batch-1", at(14) + datetime.timedelta(seconds=3),
                "IEX", ("QQQ",), (event(),),
            )
        self.assertEqual(caught.exception.reason, clock.ClockReason.SYMBOL_NOT_SELECTED)
        with self.assertRaises(clock.ClockError) as caught:
            clock.build_stream_batch(
                "batch-1", at(14), "IEX", ("SPY",),
                (event(available_at=at(14, 0) + datetime.timedelta(seconds=1)),),
            )
        self.assertEqual(caught.exception.reason, clock.ClockReason.FUTURE_DATA)


if __name__ == "__main__":
    unittest.main()
