import json
import threading
import urllib.request
import unittest
from http.server import ThreadingHTTPServer

from _load import load


dashboard = load("qie-paper", "dashboard")


class DashboardTests(unittest.TestCase):
    def test_secret_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            dashboard._safe({"api_key": "never"})

    def test_local_status_endpoint(self):
        state = {"mode": "RESEARCH_ONLY", "readiness": "BLOCKED",
                 "risk": {}, "oms": {}, "data": {}, "blockers": ["credentials"]}
        server = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.handler(lambda: state))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/status" % server.server_port) as response:
                payload = json.loads(response.read())
            self.assertEqual(payload["readiness"], "BLOCKED")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
