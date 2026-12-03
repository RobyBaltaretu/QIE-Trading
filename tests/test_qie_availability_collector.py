import datetime
import json
import unittest

from _load import load


collector = load("qie-research", "availability_collector")
adapter = load("qie-research", "alpaca_adapter")
fetcher = load("qie-research", "alpaca_fetch")
evidence = load("qie-research", "availability_probe")
config = load("qie-paper", "config")
UTC = datetime.timezone.utc


class FakeClock:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return self.value

    def sleep(self, seconds):
        self.value += datetime.timedelta(seconds=seconds)


class AvailabilityCollectorTests(unittest.TestCase):
    def test_next_five_minute_event_start_is_strictly_future(self):
        value = datetime.datetime(2026, 12, 1, 14, 34, 59, tzinfo=UTC)
        self.assertEqual(
            collector.next_five_minute_event_start(value),
            datetime.datetime(2026, 12, 1, 14, 35, tzinfo=UTC),
        )

    def test_absent_then_present_produces_bounded_observation(self):
        start = datetime.datetime(2026, 12, 1, 14, 30, tzinfo=UTC)
        clock = FakeClock(start + datetime.timedelta(minutes=4, seconds=59))
        calls = []

        def sender(unused_method, unused_url, unused_headers, unused_body, unused_timeout):
            calls.append(1)
            rows = [] if len(calls) == 1 else [{
                "t": "2026-12-01T14:30:00Z", "o": 10, "h": 11,
                "l": 9, "c": 10.5, "v": 100, "n": 2, "vw": 10.2,
            }]
            body = json.dumps({"bars": {"SPY": rows},
                               "next_page_token": None}).encode()
            return fetcher.HttpResponse(200, body)

        item = collector.observe(
            "SPY", start, config.Credentials("id", "secret"), sender,
            clock, clock.sleep, adapter, fetcher, evidence,
        )
        self.assertEqual(item.last_absent_at, start + datetime.timedelta(minutes=5))
        self.assertEqual(item.first_present_at,
                         start + datetime.timedelta(minutes=5, seconds=2))
        self.assertEqual(evidence.build_evidence((item,)).status,
                         "INSUFFICIENT_EVIDENCE")

    def test_present_on_first_poll_records_upper_bound_without_invented_absence(self):
        start = datetime.datetime(2026, 12, 1, 14, 30, tzinfo=UTC)
        clock = FakeClock(start + datetime.timedelta(minutes=4, seconds=59))

        def sender(unused_method, unused_url, unused_headers, unused_body, unused_timeout):
            return fetcher.HttpResponse(200, json.dumps({
                "bars": {"SPY": [{"t": "2026-12-01T14:30:00Z", "o": 10,
                                   "h": 11, "l": 9, "c": 10.5,
                                   "v": 100, "n": 2, "vw": 10.2}]},
                "next_page_token": None,
            }).encode())

        item = collector.observe(
            "SPY", start, config.Credentials("id", "secret"), sender,
            clock, clock.sleep, adapter, fetcher, evidence,
        )
        self.assertIsNone(item.last_absent_at)
        self.assertIsNone(item.absent_response_hash)
        self.assertEqual(evidence.build_evidence((item,)).model_delay_seconds, 5)

    def test_late_start_does_not_fabricate_evidence(self):
        start = datetime.datetime(2026, 12, 1, 14, 30, tzinfo=UTC)
        late = FakeClock(start + datetime.timedelta(minutes=5, seconds=1))
        with self.assertRaises(collector.AvailabilityCollectorError):
            collector.observe(
                "SPY", start, config.Credentials("id", "secret"),
                lambda *unused: None, late, late.sleep, adapter, fetcher, evidence,
            )


if __name__ == "__main__":
    unittest.main()
