import datetime
import unittest

from _load import load


fx = load("qie-research", "ecb_fx")
UTC = datetime.timezone.utc
XML = b"""<?xml version='1.0'?>
<Envelope xmlns='urn:ecb'><Cube><Cube time='2026-11-30'><Cube currency='USD' rate='1.1000'/></Cube>
<Cube time='2026-12-01'><Cube currency='USD' rate='1.2500'/></Cube></Cube></Envelope>"""


class EcbFxTests(unittest.TestCase):
    def test_history_is_inverted_and_available_next_day(self):
        snapshot = fx.parse_history(XML, datetime.datetime(2026, 12, 2, 12, tzinfo=UTC))
        selected = fx.rate_at(snapshot, datetime.datetime(2026, 12, 2, 10, tzinfo=UTC))
        self.assertEqual(selected.event_at.date(), datetime.date(2026, 12, 1))
        self.assertEqual(selected.quote_per_base, "0.800000000000")
        self.assertEqual(selected.available_at,
                         datetime.datetime(2026, 12, 2, tzinfo=UTC))

    def test_rate_cannot_be_used_before_conservative_availability(self):
        snapshot = fx.parse_history(XML, datetime.datetime(2026, 12, 2, 12, tzinfo=UTC))
        selected = fx.rate_at(snapshot, datetime.datetime(2026, 12, 1, 23, tzinfo=UTC))
        self.assertEqual(selected.event_at.date(), datetime.date(2026, 11, 30))
        with self.assertRaises(fx.EcbFxError):
            fx.parse_history(b"<broken", datetime.datetime(2026, 12, 2, tzinfo=UTC))

    def test_rate_at_rejects_stale_or_implausible_reference(self):
        snapshot = fx.parse_history(XML, datetime.datetime(2026, 12, 2, 12, tzinfo=UTC))
        with self.assertRaises(fx.EcbFxError):
            fx.rate_at(snapshot, datetime.datetime(2026, 12, 5, 0, tzinfo=UTC))
        malformed = snapshot._replace(rates=(snapshot.rates[-1]._replace(
            quote_per_base="0.0001"),))
        with self.assertRaises(fx.EcbFxError):
            fx.rate_at(malformed, datetime.datetime(2026, 12, 2, 10, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
