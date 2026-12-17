import json
import unittest

from _load import load


client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")


class AlpacaClientTests(unittest.TestCase):
    def setUp(self):
        self.config = config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True)
        self.credentials = config.Credentials("id", "secret")

    def test_routes_and_live_endpoint_are_allowlisted(self):
        request = client.order_by_client_id_request("qie-" + "a" * 28)
        url = client.request_url(self.config, request)
        self.assertTrue(url.startswith("https://paper-api.alpaca.markets/"))
        nested = client.order_by_id_request("broker-order-123")
        self.assertTrue(client.request_url(self.config, nested).endswith(
            "/v2/orders/broker-order-123?nested=true"))
        calendar = client.calendar_request("2026-12-01", "2026-12-31")
        self.assertIn("/v2/calendar?", client.request_url(self.config, calendar))
        self.assertIn("start=2026-12-01", client.request_url(self.config, calendar))
        with self.assertRaises(client.AlpacaClientError):
            client.calendar_request("2026-12-31", "2026-12-01")
        with self.assertRaises(client.AlpacaClientError):
            client.request_url(self.config, client.PaperRequest(
                "POST", "/v2/positions/close", (), {}, "CLOSE_ALL",
            ))

    def test_submit_success_and_definitive_reject(self):
        request = client.order_submit_request({"symbol": "TEST"})
        def success(method, url, headers, body, timeout):
            self.assertNotIn("secret", url)
            self.assertEqual(headers["APCA-API-SECRET-KEY"], "secret")
            return client.HttpResponse(200, json.dumps({"id": "1"}).encode(), {})
        self.assertEqual(client.execute(
            self.config, self.credentials, request, success,
        ).payload["id"], "1")
        def rejected(*unused):
            return client.HttpResponse(422, b'{"code":42210000}', {})
        with self.assertRaises(client.DefinitiveRejectError):
            client.execute(self.config, self.credentials, request, rejected)

    def test_submit_timeout_is_ambiguous_but_get_timeout_is_not(self):
        def timeout(*unused):
            raise TimeoutError("timeout")
        with self.assertRaises(client.AmbiguousSubmitError):
            client.execute(
                self.config, self.credentials,
                client.order_submit_request({"symbol": "TEST"}), timeout,
            )
        with self.assertRaises(client.AlpacaClientError) as caught:
            client.execute(
                self.config, self.credentials, client.account_request(), timeout,
            )
        self.assertNotIsInstance(caught.exception, client.AmbiguousSubmitError)

    def test_network_disabled_config_cannot_execute(self):
        with self.assertRaises(client.AlpacaClientError):
            client.execute(
                config.DEFAULT_CONFIG, self.credentials, client.account_request(),
                lambda *args: None,
            )

    def test_research_network_allows_reads_but_never_mutations(self):
        research = config.research_network_config(True)
        def success(*unused):
            return client.HttpResponse(200, b'{"status":"ACTIVE"}', {})
        response = client.execute(
            research, self.credentials, client.account_request(), success,
        )
        self.assertEqual(len(response.response_hash), 64)
        with self.assertRaises(client.AlpacaClientError):
            client.execute(
                research, self.credentials,
                client.order_submit_request({"symbol": "TEST"}), success,
            )


if __name__ == "__main__":
    unittest.main()
