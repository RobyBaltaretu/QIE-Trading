import json
import unittest

from _load import load


client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")


class AlpacaClientTests(unittest.TestCase):
    def setUp(self):
        self.config = config.execution_config(True, True)
        self.credentials = config.Credentials("id", "secret")

    def test_routes_and_live_endpoint_are_allowlisted(self):
        request = client.order_by_client_id_request("qie-" + "a" * 28)
        url = client.request_url(self.config, request)
        self.assertTrue(url.startswith("https://paper-api.alpaca.markets/"))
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


if __name__ == "__main__":
    unittest.main()
