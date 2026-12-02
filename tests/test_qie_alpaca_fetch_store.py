import datetime
import json
import os
import tempfile
import unittest

from _load import load


adapter = load("qie-research", "alpaca_adapter")
fetch = load("qie-research", "alpaca_fetch")
dataset = load("qie-research", "alpaca_dataset")
store = load("qie-research", "dataset_store")
config = load("qie-paper", "config")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 11, 1, 14, 30, tzinfo=UTC)
END = START + datetime.timedelta(hours=1)
RETRIEVED = datetime.datetime(2026, 11, 2, tzinfo=UTC)


def body(timestamp, token):
    return json.dumps({"bars": {"SPY": [{
        "t": timestamp, "o": 100, "h": 101, "l": 99,
        "c": 100.5, "v": 1000, "n": 50, "vw": 100.2,
    }]}, "next_page_token": token}).encode("utf-8")


class AlpacaFetchStoreTests(unittest.TestCase):
    def test_paginated_pages_are_frozen_persisted_and_verified(self):
        responses = [body("2026-11-01T14:30:00Z", "next"),
                     body("2026-11-01T14:35:00Z", None)]
        def sender(method, url, headers, request_body, timeout):
            self.assertEqual(method, "GET")
            self.assertIsNone(request_body)
            self.assertIn("feed=iex", url)
            self.assertIn("APCA-API-SECRET-KEY", headers)
            del timeout
            return fetch.HttpResponse(200, responses.pop(0))
        pages = fetch.fetch_all(
            adapter.build_historical_request(("SPY",), START, END),
            config.Credentials("id", "secret"), sender, lambda: RETRIEVED, adapter,
        )
        model = dataset.AvailabilityModel(
            "qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "e" * 64,
        )
        frozen = dataset.build_dataset(
            tuple(page.parsed_page for page in pages), model, (), RETRIEVED,
        )
        with tempfile.TemporaryDirectory() as temporary:
            result = store.persist_bundle(temporary, frozen, pages, dataset)
            verified = store.verify_bundle(result["directory"])
            self.assertEqual(verified["manifest"]["bars_hash"], frozen.bars_hash)
            self.assertEqual(store.load_bundle(
                result["directory"], adapter, dataset,
            ), frozen)
            raw_path = os.path.join(result["directory"], "page-0001.json")
            with open(raw_path, "ab") as output:
                output.write(b"tamper")
            with self.assertRaises(store.DatasetStoreError):
                store.verify_bundle(result["directory"])

    def test_repeated_token_and_non_200_fail_closed(self):
        def repeated(method, url, headers, request_body, timeout):
            del method, url, headers, request_body, timeout
            return fetch.HttpResponse(200, body("2026-11-01T14:30:00Z", "same"))
        with self.assertRaises(fetch.FetchError):
            fetch.fetch_all(
                adapter.build_historical_request(("SPY",), START, END),
                config.Credentials("id", "secret"), repeated,
                lambda: RETRIEVED, adapter, maximum_pages=3,
            )
        with self.assertRaises(fetch.FetchError):
            fetch.fetch_all(
                adapter.build_historical_request(("SPY",), START, END),
                config.Credentials("id", "secret"),
                lambda *unused: fetch.HttpResponse(429, b'{}'),
                lambda: RETRIEVED, adapter,
            )


if __name__ == "__main__":
    unittest.main()
