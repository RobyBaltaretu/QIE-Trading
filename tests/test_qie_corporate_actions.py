import datetime
import json
import tempfile
import unittest
from pathlib import Path
from _load import load

actions = load("qie-research", "corporate_actions")
fetch = load("qie-research", "alpaca_fetch")
artifacts = load("qie-research", "artifact_io")
NOW = datetime.datetime(2025, 6, 2, tzinfo=datetime.timezone.utc)


def page(token=None, rows=None):
    return fetch.HttpResponse(200, json.dumps(dict(
        corporate_actions=rows or {}, next_page_token=token)).encode())


class CorporateActionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def capture(self, responses):
        def get(url):
            self.assertTrue(url.startswith(actions.ENDPOINT + "?"))
            self.assertIn("data_quality=all", url)
            return responses.pop(0)
        return actions.capture(self.root, ("SPY",), NOW.date(), NOW.date(),
                               get, lambda: NOW, artifacts, maximum_pages=2)

    def test_incomplete_event_is_evidence_only(self):
        result = self.capture([page("a+b"), page(rows={"forward_splits": [{"symbol": "SPY"}]})])
        doc, digest = artifacts.load(result["path"])
        self.assertEqual(digest, result["content_hash"])
        self.assertEqual(doc["records"], 1)
        self.assertEqual(doc["status"], "REVIEW_REQUIRED")
        self.assertIn("page_token=a%2Bb", doc["pages"][1]["request_url"])
        self.assertEqual(doc["available_at"], NOW.isoformat())
        self.assertFalse(doc["certification_eligible"])

    def test_no_partial_evidence_on_failure(self):
        for responses in ([page("a"), page("a")], [page("a"), page("b")],
                          [fetch.HttpResponse(403, b"{}")], [fetch.HttpResponse(200, b"{}")],
                          [page(rows={"forward_splits": [None]})]):
            with self.assertRaises(actions.ActionError):
                self.capture(responses)
        self.assertEqual(list(Path(self.root).iterdir()), [])

    def test_no_record_does_not_certify_absence(self):
        doc, _ = artifacts.load(self.capture([page()])["path"])
        self.assertEqual(doc["status"], "NO_RECORDS_OBSERVED")
        self.assertFalse(doc["certification_eligible"])
