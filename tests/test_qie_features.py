import datetime
import unittest

from _load import load


pit = load("qie-research", "point_in_time")
features = load("qie-research", "features")
UTC = datetime.timezone.utc


def bars(count=21, future=False):
    start = datetime.datetime(2026, 7, 6, 13, 30, tzinfo=UTC)
    result = []
    for index in range(count):
        opened = start + datetime.timedelta(minutes=5 * index)
        price = 100 + index * 0.1
        available = opened + datetime.timedelta(minutes=5, seconds=1)
        if future and index == count - 1:
            available += datetime.timedelta(hours=1)
        result.append(pit.MarketBar(
            "SPY", "ARCX", "IEX", 300, opened, opened + datetime.timedelta(minutes=5),
            available, price, price + 0.2, price - 0.2, price + 0.1,
            1000 + index * 10, 100 + index, "RAW", "ca-v1",
        ))
    return tuple(result)


def snapshot(count=21, future=False):
    rows = bars(count, future)
    source = pit.SourceRecord(
        "fixture", "dataset-1", "IEX", rows[-1].available_at,
        "fixture://bars", "a" * 64, "TEST_ONLY",
    )
    decision = rows[-1].available_at + datetime.timedelta(seconds=1)
    if future:
        decision -= datetime.timedelta(minutes=30)
        return pit.MarketDataSnapshot(
            pit.MARKET_SNAPSHOT_SCHEMA, "snapshot-1", "SPY", decision, "IEX", 300,
            rows, pit.canonical_hash(rows), source, "universe-1",
        )
    return pit.build_market_snapshot(
        "snapshot-1", rows, source, decision, "universe-1", required_bars=count,
    )


class FeatureTests(unittest.TestCase):
    def test_core_features_are_deterministic_and_hash_bound(self):
        vector = features.compute_core_features(snapshot())
        self.assertEqual(vector, features.compute_core_features(snapshot()))
        self.assertTrue(features.validate_feature_vector(vector))
        self.assertEqual(vector.input_bar_count, 21)
        self.assertEqual(len(vector.values), 6)

    def test_insufficient_or_future_data_fails_closed(self):
        with self.assertRaises(features.FeatureError):
            features.compute_core_features(snapshot(20))
        with self.assertRaises(features.FeatureError):
            features.compute_core_features(snapshot(future=True))

    def test_snapshot_and_vector_tamper_are_detected(self):
        with self.assertRaises(features.FeatureError):
            features.compute_core_features(snapshot()._replace(bars_hash="0" * 64))
        vector = features.compute_core_features(snapshot())
        with self.assertRaises(features.FeatureError):
            features.validate_feature_vector(vector._replace(vector_hash="0" * 64))

    def test_only_latest_21_bars_are_bound_to_feature_input(self):
        vector = features.compute_core_features(snapshot(25))
        self.assertEqual(vector.input_prefix_hash, features.canonical_hash(snapshot(25).bars[-21:]))
        self.assertEqual(vector.input_bar_count, 21)

    def test_opening_feature_set_supports_orb_without_future_bars(self):
        item = snapshot(4)
        vector = features.compute_opening_features(item)
        self.assertEqual(vector.feature_set, features.OPENING_FEATURE_SET)
        self.assertEqual(vector.input_bar_count, 4)
        self.assertTrue(features.validate_feature_vector(vector))
        with self.assertRaises(features.FeatureError):
            features.compute_opening_features(snapshot(5))


if __name__ == "__main__":
    unittest.main()
