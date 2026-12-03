import datetime
import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from _load import load


operator = load("qie-research", "operator_cli")
adapter = load("qie-research", "alpaca_adapter")
fetch = load("qie-research", "alpaca_fetch")
dataset = load("qie-research", "alpaca_dataset")
store = load("qie-research", "dataset_store")
config = load("qie-paper", "config")
secrets = load("qie-paper", "secret_store")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 11, 30, 14, 30, tzinfo=UTC)
END = START + datetime.timedelta(minutes=10)
CREATED = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class FakeSecretStore:
    @staticmethod
    def load(path, credentials_type):
        del path
        return credentials_type("paper-id", "paper-secret")


class ResearchOperatorTests(unittest.TestCase):
    def test_fetch_persists_hash_bound_but_non_certifiable_bundle(self):
        body = json.dumps({"bars": {"SPY": [{
            "t": "2026-11-30T14:30:00Z", "o": 100, "h": 101,
            "l": 99, "c": 100.5, "v": 1000, "n": 50, "vw": 100.2,
        }]}, "next_page_token": None}).encode()
        calls = []
        def sender(method, url, headers, payload, timeout):
            calls.append((method, url, payload))
            return fetch.HttpResponse(200, body)
        modules = {"secret_store": FakeSecretStore, "config": config,
                   "alpaca_adapter": adapter, "alpaca_fetch": fetch,
                   "alpaca_dataset": dataset, "dataset_store": store}
        clock_values = iter((CREATED, CREATED))
        with tempfile.TemporaryDirectory() as temporary:
            result = operator.fetch_unverified(
                ("SPY",), START, END, 5, temporary, "unused", sender,
                lambda: next(clock_values), modules,
            )
            self.assertEqual(result["status"], "RESEARCH_DATASET_ONLY")
            self.assertFalse(result["certification_eligible"])
            self.assertEqual(result["bar_count"], 1)
            verified = store.verify_bundle(result["directory"])
            self.assertFalse(verified["manifest"]["certification_eligible"])
            self.assertEqual(calls[0][0], "GET")
            self.assertIsNone(calls[0][2])

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            operator._timestamp("2026-12-01T10:00:00")

    def test_one_symbol_availability_cannot_certify_other_symbols(self):
        class FakeProbe:
            @staticmethod
            def validate_evidence(unused):
                return True

            @staticmethod
            def build_evidence(unused):
                return SimpleNamespace(status="EMPIRICALLY_VERIFIED")

        evidence = SimpleNamespace(
            status="EMPIRICALLY_VERIFIED",
            observations=(SimpleNamespace(symbol="SPY"),),
        )
        with self.assertRaisesRegex(ValueError, "AAPL"):
            operator.fetch_certification_dataset(
                ("SPY", "AAPL"), START, END, evidence, "unused", "unused",
                lambda *args: self.fail("network must not be used"),
                lambda: CREATED, {"availability_probe": FakeProbe},
            )


if __name__ == "__main__":
    unittest.main()
