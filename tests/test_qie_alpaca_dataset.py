import datetime
import json
import unittest

from _load import load


adapter = load("qie-research", "alpaca_adapter")
dataset = load("qie-research", "alpaca_dataset")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 11, 1, 14, 30, tzinfo=UTC)
CREATED = datetime.datetime(2026, 11, 2, tzinfo=UTC)


def page():
    request = adapter.build_historical_request(
        ("SPY",), START, START + datetime.timedelta(hours=1),
    )
    body = json.dumps({"bars": {"SPY": [{
        "t": "2026-11-01T14:30:00Z", "o": 100, "h": 101,
        "l": 99, "c": 100.5, "v": 1000, "n": 50, "vw": 100.2,
    }]}, "next_page_token": None}).encode()
    return adapter.parse_bars_page(body, request, CREATED)


class AlpacaDatasetTests(unittest.TestCase):
    def test_explicit_verified_availability_model_builds_frozen_dataset(self):
        model = dataset.AvailabilityModel(
            "qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "e" * 64,
        )
        result = dataset.build_dataset((page(),), model, (), CREATED)
        self.assertTrue(result.certification_eligible)
        self.assertTrue(dataset.validate_dataset(result))
        self.assertEqual(result.bars[0].available_at, START + datetime.timedelta(minutes=5, seconds=1))

    def test_unverified_model_is_research_only_and_exclusions_are_hash_bound(self):
        model = dataset.AvailabilityModel(
            "qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", False, None,
        )
        exclusion = dataset.SessionExclusion("SPY", "2026-11-03", "HALT", "f" * 64)
        result = dataset.build_dataset((page(),), model, (exclusion,), CREATED)
        self.assertFalse(result.certification_eligible)
        with self.assertRaises(dataset.DatasetError):
            dataset.validate_dataset(result._replace(exclusions=()))

    def test_creation_never_rehabilitates_an_incomplete_download(self):
        model = dataset.AvailabilityModel("qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "e"*64)
        for seconds in (120, 300, 329):
            early = page()._replace(retrieved_at=START + datetime.timedelta(seconds=seconds))
            with self.assertRaises(dataset.DatasetError):
                dataset.build_dataset((early,), model, (), CREATED)
        ready = page()._replace(retrieved_at=START + datetime.timedelta(seconds=330))
        dataset.build_dataset((ready,), model, (), CREATED)

    def test_duplicate_page_and_invalid_exclusion_fail(self):
        model = dataset.AvailabilityModel(
            "qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "e" * 64,
        )
        with self.assertRaises(dataset.DatasetError):
            dataset.build_dataset((page(), page()), model, (), CREATED)
        with self.assertRaises(dataset.DatasetError):
            dataset.build_dataset((page(),), model, (
                dataset.SessionExclusion("SPY", "2026-11-03", "SILENT_DROP", "f" * 64),
            ), CREATED)
        with self.assertRaises(dataset.DatasetError):
            dataset.build_dataset((page(),), model._replace(evidence_hash=None), (), CREATED)


if __name__ == "__main__":
    unittest.main()
