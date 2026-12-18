import datetime
import json
import unittest

from _load import load, PERMIT_KEY


broker = load("qie-paper", "broker_preflight")
client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")
snapshots = load("qie-paper", "snapshots")
preflight = load("qie-paper", "preflight")
recommendation = load("qie-paper", "recommendation")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def release():
    return recommendation.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", "a" * 64, "ORB_LONG_V1",
        "TEST", "LONG", NOW, NOW + datetime.timedelta(minutes=5),
        "40", "39.4", "41.2", "1", 80, 4000, "b" * 64,
        "c" * 64, "paper-res-" + "d" * 24,
        "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
    )


class BrokerPreflightTests(unittest.TestCase):
    def setUp(self):
        self.credentials = config.Credentials("id", "secret")
        self.data_health = preflight.DataHealth("IEX", True, 0, NOW, 5, "f" * 64)

    def sender(self, method, url, headers, body, timeout):
        del method, headers, body, timeout
        if url.endswith("/v2/account"):
            payload = {"status": "ACTIVE", "trading_blocked": False,
                       "account_blocked": False, "trade_suspended_by_user": False,
                       "buying_power": "200"}
        elif url.endswith("/v2/assets/TEST"):
            payload = {"symbol": "TEST", "status": "active", "tradable": True,
                       "fractionable": True, "class": "us_equity"}
        elif url.endswith("/v2/clock"):
            payload = {"is_open": True, "timestamp": "2026-12-01T15:00:00Z",
                       "next_close": "2026-12-01T21:00:00Z"}
        else:
            payload = []
        return client.HttpResponse(200, json.dumps(payload).encode("utf-8"), {})

    def test_attestation_binds_all_responses_release_and_mode(self):
        item = release()
        report = broker.collect(
            item, self.credentials, config.DEFAULT_CONFIG._replace(
                mode="PAPER", network_enabled=True, owner_paper_authorized=True),
            self.data_health, (), 0, False, NOW, self.sender, client, snapshots,
            preflight, signing_key=PERMIT_KEY)
        self.assertTrue(preflight.validate_report(report, item, PERMIT_KEY))
        self.assertEqual(len(report.response_hashes), 5)
        for i in range(5):
            hashes = list(report.response_hashes)
            hashes[i] = "0" * 64
            with self.subTest(index=i), self.assertRaises(preflight.PreflightError):
                preflight.validate_report(report._replace(response_hashes=tuple(hashes)), item, PERMIT_KEY)
        for changed, candidate, key in (
                (report, item._replace(entry_price="40.01"), PERMIT_KEY),
                (report._replace(preview_only=True), item, PERMIT_KEY),
                (report._replace(signature=""), item, PERMIT_KEY),
                (report, item, b"x" * 32)):
            with self.assertRaises(preflight.PreflightError):
                preflight.validate_report(changed, candidate, key)

    def test_non_fractionable_evidence_and_signed_one_share_limit(self):
        def sender(*args):
            result = self.sender(*args)
            if args[1].endswith("/v2/assets/TEST"):
                return client.HttpResponse(200, json.dumps(dict(
                    symbol="TEST", status="active", tradable=True, fractionable=False,
                    **{"class": "us_equity"})).encode(), {})
            return result
        for qty, price in (("1", "40"), ("2", "20"), ("0.5", "80")):
            item = release()._replace(quantity=qty, entry_price=price)
            report = broker.collect(
                item, self.credentials, config.DEFAULT_CONFIG._replace(
                    mode="PAPER", network_enabled=True, owner_paper_authorized=True),
                self.data_health, (), 0, False, NOW, sender, client, snapshots,
                preflight, signing_key=PERMIT_KEY)
            self.assertTrue(preflight.validate_report(report, item, PERMIT_KEY))
            self.assertEqual(report.status == preflight.PreflightStatus.READY, qty == "1")
            if qty != "1":
                self.assertEqual(report.reasons, ("ONE_SHARE_LIMIT",))
                with self.assertRaises(preflight.PreflightError):
                    preflight.validate_report(report, release(), PERMIT_KEY)
            with self.assertRaises(preflight.PreflightError):
                preflight.validate_report(report._replace(schema_version="qie.paper-preflight.v2"),
                                          item, PERMIT_KEY)

    def test_real_get_composition_is_ready_only_with_execution_authorized(self):
        report = broker.collect(
            release(), self.credentials, config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True),
            self.data_health, (), 0, False, NOW, self.sender,
            client, snapshots, preflight,
        )
        self.assertEqual(report.status, preflight.PreflightStatus.READY)

    def test_read_only_collection_works_but_preflight_remains_not_ready(self):
        report = broker.collect(
            release(), self.credentials, config.research_network_config(True),
            self.data_health, (), 0, False, NOW, self.sender,
            client, snapshots, preflight,
        )
        self.assertEqual(report.status, preflight.PreflightStatus.NOT_READY)
        self.assertIn("EXECUTION_CONFIG_DISABLED", report.reasons)


if __name__ == "__main__":
    unittest.main()
