import datetime
import json
import tempfile
import unittest
from pathlib import Path
from _load import load

history = load("qie-research", "listing_history")
artifacts = load("qie-research", "artifact_io")
client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")
NOW = datetime.datetime(2025, 1, 2, 13, tzinfo=datetime.timezone.utc)


def directory(url):
    name = url.split("/")[-1].split(".")[0]
    row = "SPY|Example|Q|N|N|100|Y|N" if name == "nasdaqlisted" else "QQQ|Other|N|QQQ|Y|100|N|QQQ"
    body = history.FILES[name] + "\n" + row + "\nFile Creation Time: 0102202508:00|||||||"
    return client.HttpResponse(200, body.encode(), {})


def assets(status):
    def sender(method, url, headers, body, timeout):
        assert method == "GET" and body is None and "status=" + status in url
        assert url.startswith("https://paper-api.alpaca.markets/v2/assets?")
        rows = [{"id": status, "symbol": "SPY", "class": "us_equity",
                 "tradable": status == "active", "status": status, "exchange": "NYSE"}]
        return client.HttpResponse(200, json.dumps(rows).encode(), {})
    return client.execute(config.research_network_config(True), config.Credentials("test", "test"),
                          client.directory_request(status), sender)


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name

    def test_observed_only_and_reused_ticker_preserves_both_asset_ids(self):
        saved = history.freeze(self.root, directory, assets, lambda: NOW, artifacts)
        doc = history.as_of(self.root, NOW, artifacts)
        self.assertEqual(len(doc["records"]), 2)
        self.assertFalse(doc["records"]["inactive"]["tradable"])
        self.assertFalse(doc["certification_eligible"])
        for delta in (-1, 86400):
            with self.assertRaises(history.DirectoryError):
                history.as_of(self.root, NOW + datetime.timedelta(seconds=delta), artifacts)
        with self.assertRaises(history.DirectoryError):
            history.freeze(self.root, directory, assets, lambda: NOW, artifacts)
        Path(saved["path"]).write_text("{}")
        with self.assertRaises(artifacts.ArtifactError):
            history.as_of(self.root, NOW, artifacts)

    def test_broken_inputs_cannot_publish(self):
        with self.assertRaises(history.DirectoryError):
            history.freeze(self.root, lambda url: client.HttpResponse(200, b"partial", {}),
                           assets, lambda: NOW, artifacts)
        with self.assertRaises(history.DirectoryError):
            history.freeze(self.root, directory, lambda status: assets("active"), lambda: NOW, artifacts)
        with self.assertRaises(history.DirectoryError):
            history.as_of(self.root, NOW, artifacts)

    def test_directory_route_does_not_allow_arbitrary_queries(self):
        req = client.directory_request("active")
        for changed in (req._replace(method="POST"), req._replace(query=req.query * 2),
                        req._replace(query=(("asset_class", "crypto"), ("status", "active")))):
            with self.assertRaises(client.AlpacaClientError):
                client.request_url(config.research_network_config(True), changed)
