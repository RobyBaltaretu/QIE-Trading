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
    def test_delayed_minute_pagination_provenance_and_reload(self):
        for feed in ("iex", "sip"):
            with self.subTest(feed=feed), tempfile.TemporaryDirectory() as temporary:
                req = adapter.minute_history(("SPY",), START, END, feed, RETRIEVED)
                responses = [body("2026-11-01T14:30:00Z", "next"),
                             body("2026-11-01T14:31:00Z", None)]

                def sender(method, url, headers, request_body, timeout):
                    self.assertEqual(method, "GET")
                    self.assertIn("feed=" + feed, url)
                    self.assertIn("timeframe=1Min", url)
                    self.assertIn("asof=-", url)
                    return fetch.HttpResponse(200, responses.pop(0))

                pages = fetch.fetch_all(req, config.Credentials("id", "secret"), sender,
                                        lambda: RETRIEVED, adapter)
                model = dataset.AvailabilityModel("qie.bar-end-delay.v1", 1,
                    "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "e"*64)
                frozen = dataset.build_dataset([p.parsed_page for p in pages], model, (), RETRIEVED)
                self.assertFalse(frozen.certification_eligible)
                self.assertEqual(frozen.feed, feed.upper())
                self.assertEqual(frozen.bars[1].timeframe_seconds, 60)
                self.assertEqual(frozen.bars[1].available_at, RETRIEVED)
                self.assertEqual(frozen.bars[1].source_response_hash, pages[1].response_hash)
                result = store.persist_bundle(temporary, frozen, pages, dataset)
                self.assertEqual(store.load_bundle(result["directory"], adapter, dataset), frozen)
                manifest_path = os.path.join(result["directory"], "manifest.json")
                with open(manifest_path, encoding="utf8") as source:
                    manifest = json.load(source)
                manifest["pages"][1]["request_hash"] = "0"*64
                with open(manifest_path, "w", encoding="utf8") as dest:
                    json.dump(manifest, dest)
                with self.assertRaises(store.DatasetStoreError):
                    store.load_bundle(result["directory"], adapter, dataset)
                with self.assertRaises(dataset.DatasetError):
                    dataset.build_dataset([pages[0].parsed_page, pages[1].parsed_page._replace(
                        adapter_version=adapter.ADAPTER_VERSION)], model, (), RETRIEVED)

    def test_minute_cutoff_is_rechecked_before_network(self):
        now = END + datetime.timedelta(minutes=16)
        req = adapter.minute_history(("SPY",), START, END, "sip", now)
        with self.assertRaises(adapter.AlpacaAdapterError):
            fetch.fetch_all(req, config.Credentials("id", "secret"),
                            lambda *args: self.fail("unexpected network"),
                            lambda: now - datetime.timedelta(microseconds=1), adapter)
        for t in ("2026-11-01T14:29:00Z", "2026-11-01T14:30:01Z", "2026-11-01T15:31:00Z"):
            with self.assertRaises(adapter.AlpacaAdapterError):
                adapter.parse_bars_page(body(t, None), req, now)
        with self.assertRaises(adapter.AlpacaAdapterError):
            adapter.parse_request_url(adapter.request_url(req, now=now).replace("asof=-", "asof=2020-01-01"),
                                      now=now)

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
