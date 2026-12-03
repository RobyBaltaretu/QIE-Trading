import datetime
import os
import tempfile
import unittest
from types import SimpleNamespace

from _load import load


access = load("qie-paper", "operator_access")
private = load("qie-paper", "paper_private")
snapshots = load("qie-paper", "snapshots")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 3, 15, 30, tzinfo=UTC)


class FakeSecretStore:
    @staticmethod
    def _dpapi_protect(value):
        return b"protected:" + value

    @staticmethod
    def _dpapi_unprotect(value):
        if not value.startswith(b"protected:"):
            raise RuntimeError("invalid")
        return value[len(b"protected:"):]

    @staticmethod
    def load(unused_path, unused_type):
        return "paper-only"


class PrivatePanelTests(unittest.TestCase):
    def test_operator_token_is_stored_encrypted_and_verified(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "operator.dpapi")
            self.assertTrue(access.ensure(path, FakeSecretStore))
            token = access.load(path, FakeSecretStore)
            self.assertFalse(access.ensure(path, FakeSecretStore))
            self.assertTrue(access.verify(path, FakeSecretStore, token))
            self.assertFalse(access.verify(path, FakeSecretStore, token + "bad"))
            with open(path, "rb") as source:
                self.assertTrue(source.read().startswith(b"protected:"))

    def test_private_projection_uses_only_get_and_omits_account_identity(self):
        requests = []
        payloads = {
            "account": {"status": "ACTIVE", "trading_blocked": False,
                        "account_blocked": False, "trade_suspended_by_user": False,
                        "buying_power": "1000", "cash": "750", "equity": "1000",
                        "account_number": "PRIVATE-ACCOUNT"},
            "clock": {"is_open": True, "timestamp": NOW.isoformat(),
                      "next_close": (NOW + datetime.timedelta(hours=6)).isoformat()},
            "orders": [],
            "positions": [{"symbol": "SPY", "qty": "1",
                           "avg_entry_price": "500", "current_price": "510",
                           "market_value": "510", "unrealized_pl": "10"}],
        }

        class FakeClient:
            urllib_sender = staticmethod(lambda *unused: None)
            account_request = staticmethod(lambda: SimpleNamespace(method="GET", kind="account"))
            clock_request = staticmethod(lambda: SimpleNamespace(method="GET", kind="clock"))
            orders_request = staticmethod(lambda: SimpleNamespace(method="GET", kind="orders"))
            positions_request = staticmethod(lambda: SimpleNamespace(method="GET", kind="positions"))

            @staticmethod
            def execute(config, credentials, request, sender):
                requests.append(request.method)
                return SimpleNamespace(payload=payloads[request.kind],
                                       response_hash="a" * 64)

        modules = {"secret_store": FakeSecretStore,
                   "config": SimpleNamespace(Credentials=object,
                       research_network_config=lambda enabled: SimpleNamespace(
                           mode="RESEARCH_ONLY", network_enabled=enabled)),
                   "alpaca_client": FakeClient, "snapshots": snapshots}
        result = private.capture("unused", modules, NOW)
        self.assertEqual(requests, ["GET"] * 4)
        self.assertEqual(result["account"]["buying_power_usd"], "1000")
        self.assertEqual(result["positions"][0]["unrealized_pl_usd"], "10")
        self.assertNotIn("PRIVATE-ACCOUNT", str(result))


if __name__ == "__main__":
    unittest.main()
