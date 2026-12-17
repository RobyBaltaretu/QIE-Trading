import datetime
import json
import os
import tempfile
import unittest

from _load import load


orchestrator = load("qie-paper", "paper_orchestrator")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class PaperOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.modules = {name: load("qie-paper", name) for name in (
            "recommendation", "reservations", "broker_preflight", "alpaca_client",
            "snapshots", "preflight", "oms", "execution",
        )}
        self.modules.update({name: load("qie-research", name) for name in (
            "sizing", "policy", "point_in_time",
        )})
        self.modules["risk_gateway"] = load("trader-risk", "gateway")
        self.temp = tempfile.TemporaryDirectory()
        self.reservations = self.modules["reservations"].connect(
            os.path.join(self.temp.name, "reservations.sqlite3"),
        )

    def tearDown(self):
        self.reservations.close()
        self.temp.cleanup()

    def test_complete_dry_run_uses_gets_and_materializes_but_never_sends_post(self):
        fx = self.modules["point_in_time"].FxRate(
            "qie.fx-rate.v1", "USD", "EUR", NOW - datetime.timedelta(days=1),
            NOW - datetime.timedelta(hours=1), "0.92", "a" * 64,
        )
        request = self.modules["sizing"].SizingRequest(
            self.modules["sizing"].SIZING_SCHEMA, "rec-dry-1", "RESEARCH_ONLY", "TEST", "TECH",
            "LONG", NOW, "40", "39.2", 0, 0, 0, 0, 0, 0, 0, 0, False,
        )
        proposal = orchestrator.Proposal(
            "rec-dry-1", "ORB_LONG_V1", "TEST", "TECH", NOW,
            NOW + datetime.timedelta(minutes=5), "40", "39.2", "41.2",
            "CANDIDATE", "b" * 64, "QUANT_GATE_PASS", "c" * 64, 320,
            "0.03", "1.4", "5", True, "UPWARD_TREND", "d" * 64,
            "e" * 64, "f" * 64,
        )
        gateway = self.modules["risk_gateway"]
        gateway_snapshot = gateway.RiskSnapshot(
            gateway.SCHEMA_VERSION, "risk-dry-1", gateway.RESEARCH_ONLY,
            NOW, "TEST", "LONG", 40.0, 39.2, 41.2,
            gateway.QuoteSnapshot(
                "TEST", 39.99, 40.01, NOW - datetime.timedelta(seconds=2),
                NOW - datetime.timedelta(seconds=1), "IEX"),
            True, True, True, False,
        )
        with self.assertRaises(orchestrator.PaperOrchestratorError):
            orchestrator.prepare(
                proposal, request, self.modules["policy"].DEFAULT_POLICY.risk, fx,
                self.reservations, self.modules, NOW,
            )
        with self.assertRaises(orchestrator.PaperOrchestratorError):
            orchestrator.prepare(
                proposal, request, self.modules["policy"].DEFAULT_POLICY.risk, fx,
                self.reservations, self.modules, NOW,
                gateway_snapshot._replace(kill_switch=True),
            )
        stale = gateway_snapshot._replace(quote=gateway_snapshot.quote._replace(
            event_time=NOW - datetime.timedelta(minutes=20),
            received_time=NOW - datetime.timedelta(minutes=20)))
        with self.assertRaises(orchestrator.PaperOrchestratorError):
            orchestrator.prepare(
                proposal, request, self.modules["policy"].DEFAULT_POLICY.risk, fx,
                self.reservations, self.modules, NOW, stale,
            )
        unknown_status = gateway_snapshot._replace(
            quote=gateway_snapshot.quote._replace(trading_status="UNKNOWN"))
        with self.assertRaises(orchestrator.PaperOrchestratorError):
            orchestrator.prepare(
                proposal, request, self.modules["policy"].DEFAULT_POLICY.risk, fx,
                self.reservations, self.modules, NOW, unknown_status,
            )
        self.assertEqual(self.reservations.execute(
            "SELECT COUNT(*) FROM paper_risk_reservations").fetchone()[0], 0)
        prepared = orchestrator.prepare(
            proposal, request, self.modules["policy"].DEFAULT_POLICY.risk, fx,
            self.reservations, self.modules, NOW, gateway_snapshot,
        )
        self.assertEqual(prepared.release.status, "PREVIEW_ONLY")
        self.assertIsNone(prepared.card.paper_authorization_hash)
        with self.assertRaises(TypeError):
            orchestrator.Proposal(**proposal._asdict(), paper_program_authorized=True)
        with self.assertRaises(orchestrator.PaperOrchestratorError):
            orchestrator.execute(prepared, None, None, None, None, None, None, None, None, NOW, {})
        methods = []

        def sender(method, url, headers, body, timeout):
            del headers, timeout
            methods.append(method)
            self.assertEqual((method, body), ("GET", None))
            if url.endswith("/v2/account"):
                payload = {"status": "ACTIVE", "trading_blocked": False,
                           "account_blocked": False, "trade_suspended_by_user": False,
                           "buying_power": "200"}
            elif url.endswith("/v2/assets/TEST"):
                payload = {"symbol": "TEST", "status": "active", "tradable": True,
                           "fractionable": True, "class": "us_equity"}
            elif url.endswith("/v2/clock"):
                payload = {"is_open": True, "timestamp": NOW.isoformat(),
                           "next_close": (NOW + datetime.timedelta(hours=6)).isoformat()}
            else:
                payload = []
            return self.modules["alpaca_client"].HttpResponse(
                200, json.dumps(payload).encode(), {},
            )

        result = orchestrator.dry_run(
            prepared, load("qie-paper", "config").Credentials("id", "secret"),
            load("qie-paper", "config").research_network_config(True),
            self.modules["preflight"].DataHealth("IEX", True, 0, NOW, 5, "2" * 64),
            (), 0, False,
            "AUTORIZO PAPER QIE %s" % prepared.card.card_hash[:12],
            self.reservations, lambda at: True, sender, NOW, self.modules,
        )
        self.assertEqual((result.get_calls, result.post_calls), (5, 0))
        self.assertTrue(result.preflight_report.preview_only)
        self.assertEqual(result.oms_preview_state, "PREPARED")
        self.assertEqual(methods, ["GET"] * 5)
        self.assertEqual((result.preview.method, result.preview.post_calls), ("POST", 0))
        self.assertEqual(result.preview.payload["order_class"], "bracket")
        self.assertEqual(result.preview.intent.symbol, "TEST")


if __name__ == "__main__":
    unittest.main()
