import datetime
import os
import tempfile
import unittest

from _load import load


store = load("qie-research", "availability_store")
probe = load("qie-research", "availability_probe")
UTC = datetime.timezone.utc


class AvailabilityStoreTests(unittest.TestCase):
    def test_observation_round_trip_and_duplicate_rejection(self):
        start = datetime.datetime(2026, 12, 1, 14, 30, tzinfo=UTC)
        end = start + datetime.timedelta(minutes=5)
        item = probe.AvailabilityObservation(
            "SPY", start, 300, end - datetime.timedelta(seconds=1),
            end, end + datetime.timedelta(seconds=2),
            "1" * 64, "2" * 64, "3" * 64,
        )
        with tempfile.TemporaryDirectory() as temporary:
            connection = store.connect(os.path.join(temporary, "observations.sqlite3"))
            store.add(connection, item, probe)
            self.assertEqual(store.all_observations(connection, probe), (item,))
            with self.assertRaises(store.AvailabilityStoreError):
                store.add(connection, item, probe)
            connection.close()


if __name__ == "__main__":
    unittest.main()
