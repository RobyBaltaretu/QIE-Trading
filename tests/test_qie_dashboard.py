import base64
import json
import os
import threading
import tempfile
import urllib.request
import urllib.error
import unittest
from http.server import HTTPServer
from unittest import mock

from _load import load


dashboard = load("qie-paper", "dashboard")


def authed_urlopen(value, **kwargs):
    request = (urllib.request.Request(value) if isinstance(value, str) else value)
    basic = base64.b64encode(b"qie:valid-token").decode("ascii")
    request.add_header("Authorization", "Basic " + basic)
    return urllib.request.urlopen(request, **kwargs)


class DashboardTests(unittest.TestCase):
    def test_panel_admission_limits_and_recovers(self):
        server = dashboard.create_server(lambda: {}, port=0)
        try:
            for _ in range(16):
                self.assertTrue(server.slots.acquire(blocking=False))
            with mock.patch.object(server, "shutdown_request") as refused:
                server.process_request("excess", ("127.0.0.1", 1))
                refused.assert_called_once_with("excess")
            with mock.patch.object(server, "finish_request"), mock.patch.object(server, "shutdown_request"):
                server.process_request_thread("accepted", ("127.0.0.1", 2))
            self.assertTrue(server.slots.acquire(blocking=False))
        finally:
            server.server_close()

    def test_rate_limit_precedes_provider_and_refills(self):
        clock = [0.0]
        budget = dashboard.RequestBudget(1, 1, lambda: clock[0])
        provider = mock.Mock(return_value={})
        with mock.patch.object(dashboard, "RequestBudget", return_value=budget):
            server = dashboard.create_server(provider, port=0, private_auth=lambda token: token == "valid-token")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = "http://127.0.0.1:%d/api/status" % server.server_port
            with authed_urlopen(url) as first:
                self.assertEqual(first.status, 200)
            with self.assertRaises(urllib.error.HTTPError) as limited:
                authed_urlopen(url)
            self.assertEqual(limited.exception.code, 429)
            self.assertEqual(limited.exception.headers["Retry-After"], "1")
            limited.exception.close()
            self.assertEqual(provider.call_count, 1)
            clock[0] = 1.0
            with authed_urlopen(url) as recovered:
                self.assertEqual(recovered.status, 200)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_unhandled_read_is_logged_without_error_details(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "errors.jsonl")

            def failing_status():
                raise RuntimeError("secret-marker")

            server = dashboard.create_server(
                failing_status, port=0, error_log_path=path,
                private_auth=lambda token: token == "valid-token")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with self.assertRaises(urllib.error.HTTPError) as failed:
                    authed_urlopen(
                        "http://127.0.0.1:%d/api/status" % server.server_port)
                self.assertEqual(failed.exception.code, 500)
                self.assertEqual(failed.exception.read(), b'{"error":"internal_read_error"}')
                failed.exception.close()
                with open(path, encoding="utf-8") as source:
                    entry = json.loads(source.readline())
                self.assertEqual(entry["route"], "/api/status")
                self.assertEqual(entry["error_type"], "RuntimeError")
                self.assertNotIn("secret-marker", json.dumps(entry))
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_secret_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            dashboard._safe({"api_key": "never"})

    def test_api_and_page_require_operator_auth_and_trusted_host(self):
        server = dashboard.create_server(
            lambda: {"mode": "RESEARCH_ONLY"}, port=0,
            private_auth=lambda token: token == "valid-token")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:%d" % server.server_port
            for path in ("/", "/api/status"):
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    urllib.request.urlopen(base + path)
                self.assertEqual(denied.exception.code, 401)
                self.assertIn("Basic", denied.exception.headers["WWW-Authenticate"])
                denied.exception.close()
            foreign = urllib.request.Request(base + "/api/status",
                                             headers={"Host": "foreign.example"})
            with self.assertRaises(urllib.error.HTTPError) as denied_host:
                authed_urlopen(foreign)
            self.assertEqual(denied_host.exception.code, 421)
            denied_host.exception.close()
            with authed_urlopen(base + "/api/status") as response:
                self.assertEqual(json.loads(response.read())["mode"], "RESEARCH_ONLY")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_slow_private_read_does_not_block_status(self):
        entered = threading.Event()
        release = threading.Event()
        errors = []

        def private_provider():
            entered.set()
            if not release.wait(3):
                raise TimeoutError("test private read timed out")
            return {"account": {"status": "ACTIVE"}}

        server = dashboard.create_server(
            lambda: {"readiness": "BLOCKED"}, port=0,
            private_provider=private_provider,
            private_auth=lambda token: token == "valid-token")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def read_private():
            try:
                request = urllib.request.Request(
                    "http://127.0.0.1:%d/api/private/account" % server.server_port,
                    headers={"X-QIE-Operator-Token": "valid-token"})
                with authed_urlopen(request, timeout=4) as response:
                    response.read()
            except Exception as exc:
                errors.append(exc)

        pending = threading.Thread(target=read_private, daemon=True)
        pending.start()
        try:
            self.assertTrue(entered.wait(2))
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/status" % server.server_port,
                    timeout=1) as response:
                self.assertEqual(json.loads(response.read())["readiness"],
                                 "BLOCKED")
        finally:
            release.set()
            pending.join(4)
            server.shutdown()
            server.server_close()
            thread.join(4)
        self.assertEqual(errors, [])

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
        chart = {"available": True, "symbol": "SPY", "timeframe": "5Min", "bars": []}
        chart_summary = {"available": True, "items": []}
        quotes = {"available": True, "feed": "iex", "items": []}
        research = {"availability": {"observation_count": 0},
                    "stream": {"status": "NOT_OBSERVED"}}
        private = {"account": {"buying_power_usd": "1000.00"},
                   "positions": []}
        private_calls = []
        def private_provider():
            private_calls.append(True)
            return private
        server = HTTPServer(("127.0.0.1", 0), dashboard.handler(
            lambda: state, lambda: evidence, lambda unused_symbol: bars,
            lambda unused_before: audit, lambda: paper,
            lambda unused_symbol, unused_timeframe: chart,
            lambda: chart_summary, lambda: research,
            private_provider, lambda candidate: candidate == "valid-token",
            quote_provider=lambda: quotes))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/status" % server.server_port) as response:
                payload = json.loads(response.read())
            self.assertEqual(payload["readiness"], "BLOCKED")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/evidence" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), evidence)
                self.assertEqual(entry.headers["Cache-Control"], "no-store")
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/bars?symbol=SPY" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), bars)
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/audit" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), audit)
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/paper" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), paper)
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/chart?symbol=SPY&timeframe=5Min" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), chart)
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/chart-summary" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), chart_summary)
            with self.assertRaises(urllib.error.HTTPError) as denied_quotes:
                authed_urlopen(
                    "http://127.0.0.1:%d/api/quotes" % server.server_port)
            self.assertEqual(denied_quotes.exception.code, 401)
            denied_quotes.exception.close()
            request = urllib.request.Request(
                "http://127.0.0.1:%d/api/quotes" % server.server_port,
                headers={"X-QIE-Operator-Token": "valid-token"})
            with authed_urlopen(request) as entry:
                self.assertEqual(json.loads(entry.read()), quotes)
            with authed_urlopen(
                    "http://127.0.0.1:%d/api/research-progress" % server.server_port) as entry:
                self.assertEqual(json.loads(entry.read()), research)
            with self.assertRaises(urllib.error.HTTPError) as denied:
                authed_urlopen(
                    "http://127.0.0.1:%d/api/private/account" % server.server_port)
            self.assertEqual(denied.exception.code, 401)
            denied.exception.close()
            self.assertEqual(private_calls, [])
            request = urllib.request.Request(
                "http://127.0.0.1:%d/api/private/account" % server.server_port,
                headers={"X-QIE-Operator-Token": "valid-token"})
            with authed_urlopen(request) as entry:
                self.assertEqual(json.loads(entry.read()), private)
            self.assertEqual(len(private_calls), 1)
            with self.assertRaises(urllib.error.HTTPError) as invalid_chart:
                authed_urlopen(
                    "http://127.0.0.1:%d/api/chart?symbol=SPY" % server.server_port)
            self.assertEqual(invalid_chart.exception.code, 400)
            invalid_chart.exception.close()
            with self.assertRaises(urllib.error.HTTPError) as invalid:
                authed_urlopen(
                    "http://127.0.0.1:%d/api/bars?bad=SPY" % server.server_port)
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
            with authed_urlopen(
                    "http://127.0.0.1:%d/" % server.server_port) as page:
                self.assertIn(b"QIE", page.read())
                self.assertIn("script-src 'self'", page.headers["Content-Security-Policy"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
