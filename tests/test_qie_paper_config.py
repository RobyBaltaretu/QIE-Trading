import unittest

from _load import load


config = load("qie-paper", "config")


class PaperConfigTests(unittest.TestCase):
    def test_default_is_offline_research_only_and_live_forbidden(self):
        self.assertTrue(config.validate_config(config.DEFAULT_CONFIG))
        with self.assertRaises(config.PaperConfigError):
            config.validate_config(config.DEFAULT_CONFIG, for_execution=True)

    def test_only_exact_paper_and_data_hosts_are_allowed(self):
        for value in (
                config.DEFAULT_CONFIG._replace(trading_base_url="https://api.alpaca.markets"),
                config.DEFAULT_CONFIG._replace(trading_base_url="http://paper-api.alpaca.markets"),
                config.DEFAULT_CONFIG._replace(trading_base_url="https://paper-api.alpaca.markets.evil.test")):
            with self.assertRaises(config.PaperConfigError):
                config.validate_config(value)

    def test_credentials_are_redacted_and_loaded_only_from_mapping(self):
        credentials = config.credentials_from_environment({
            "ALPACA_API_KEY_ID": "key-id", "ALPACA_API_SECRET_KEY": "secret",
        })
        self.assertNotIn("key-id", repr(credentials))
        self.assertNotIn("secret", repr(credentials))
        self.assertEqual(credentials.headers()["APCA-API-KEY-ID"], "key-id")

    def test_production_config_is_read_only(self):
        with self.assertRaises(config.PaperConfigError):
            config.validate_config(config.research_network_config(True), for_execution=True)
        client = load("qie-paper", "alpaca_client")
        from unittest.mock import patch
        with patch.object(client.urllib.request, "build_opener") as opener:
            for method in ("POST", "DELETE"):
                with self.assertRaises(client.AlpacaClientError):
                    client.urllib_sender(method, config.PAPER_BASE_URL, {}, None, 1)
            opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
