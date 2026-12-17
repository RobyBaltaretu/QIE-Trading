import datetime
import json
import unittest

from _load import load


validation = load("qie-paper", "read_only_validation")
client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")
snapshots = load("qie-paper", "snapshots")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class ReadOnlyValidationTests(unittest.TestCase):
    def test_only_get_routes_are_called_and_report_is_redacted(self):
        calls = []
        def sender(method, url, headers, body, timeout):
            calls.append((method, url, body))
            if url.endswith("/v2/account"):
                payload = {"status": "ACTIVE", "trading_blocked": False,
                           "account_blocked": False, "trade_suspended_by_user": False,
                           "buying_power": "100000"}
            elif url.endswith("/v2/clock"):
                payload = {"is_open": True, "timestamp": "2026-12-01T15:00:00Z",
                           "next_close": "2026-12-01T21:00:00Z"}
            elif "/v2/assets/" in url:
                symbol = url.rsplit("/", 1)[1]
                payload = {"symbol": symbol, "status": "active", "tradable": True,
                           "fractionable": True, "class": "us_equity"}
            else:
                payload = []
            return client.HttpResponse(200, json.dumps(payload).encode(), {})
        report = validation.collect(
            config.Credentials("paper-id", "paper-secret"), ("SPY", "AAPL"),
            config.research_network_config(True), sender, client, snapshots, NOW,
        )
        public = validation.redacted_dict(report)
        self.assertEqual(public["status"], "READ_ONLY_OK")
        self.assertEqual(len(calls), 6)
        self.assertTrue(all(call[0] == "GET" and call[2] is None for call in calls))
        self.assertNotIn("paper-secret", json.dumps(public))
        self.assertNotIn("buying_power", public)

    def test_execution_config_or_inventory_mismatch_cannot_report_ok(self):
        with self.assertRaises(validation.ReadOnlyValidationError):
            validation.collect(
                config.Credentials("id", "secret"), ("SPY",),
                config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True), lambda *args: None,
                client, snapshots, NOW,
            )


if __name__ == "__main__":
    unittest.main()
