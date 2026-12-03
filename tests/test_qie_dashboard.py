import json
import threading
import urllib.request
import urllib.error
import unittest
from http.server import HTTPServer

from _load import load


dashboard = load("qie-paper", "dashboard")


class DashboardTests(unittest.TestCase):
    def test_secret_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            dashboard._safe({"api_key": "never"})

    def test_local_status_endpoint(self):
        state = {"mode": "RESEARCH_ONLY", "readiness": "BLOCKED",
                 "risk": {}, "oms": {}, "data": {}, "blockers": ["credentials"]}
        evidence = {"source": "readiness_registry", "items": [
            {"kind": "DATASET", "status": "RESEARCH_ONLY", "valid": False}]}
        bars = {"symbol": "SPY", "source": "local_stream_ledger",
                "verified": True, "bars": []}
        audit = {"source": "local_paper_audit", "verified": True,
                 "events": [], "next_before": None}
        paper = {"available": False, "fresh": False, "report": None}
        server = HTTPServer(("127.0.0.1", 0), dashboard.handler(
            lambda: state, lambda: evidence, lambda unused_symbol: bars,
            lambda unused_before: audit, lambda: paper))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/status" % server.server_port) as response:
                payload = json.loads(response.read())
            self.assertEqual(payload["readiness"], "BLOCKED")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/evidence" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), evidence)
                self.assertEqual(entry.headers["Cache-Control"], "no-store")
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/bars?symbol=SPY" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), bars)
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/audit" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), audit)
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/paper" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), paper)
            with self.assertRaises(urllib.error.HTTPError) as invalid:
                urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/bars?bad=SPY" % server.server_port)
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % server.server_port) as page:
                self.assertIn(b"QIE", page.read())
                self.assertIn("script-src 'self'", page.headers["Content-Security-Policy"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
