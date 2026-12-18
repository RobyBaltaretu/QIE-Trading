import datetime
import json
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


recommendation = load("qie-paper", "recommendation")
reservations = load("qie-paper", "reservations")
preflight = load("qie-paper", "preflight")
oms = load("qie-paper", "oms")
config = load("qie-paper", "config")
client = load("qie-paper", "alpaca_client")
execution = load("qie-paper", "execution")
observability = load("qie-paper", "observability")
performance = load("qie-paper", "performance")

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class FirstPaperShadowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.oms_db = oms.connect(os.path.join(self.temp.name, "oms.sqlite3"))
        self.risk_db = reservations.connect(os.path.join(self.temp.name, "risk.sqlite3"))
        self.audit_db = observability.connect(os.path.join(self.temp.name, "audit.sqlite3"))
        self.performance_db = performance.connect(os.path.join(self.temp.name, "performance.sqlite3"))

    def tearDown(self):
        for connection in (
                self.oms_db, self.risk_db, self.audit_db, self.performance_db):
            connection.close()
        self.temp.cleanup()

    def test_complete_mechanical_path_is_deterministic_and_durable(self):
        recommendation_id = "shadow-rec-1"
        risk_hash = "f" * 64
        reservation_id = reservations.derive_reservation_id(
            recommendation_id, risk_hash,
        )
        item = recommendation.RecommendationInput(
            recommendation_id, "ORB_LONG_V1", "TEST", "LONG", NOW,
            NOW + datetime.timedelta(minutes=5), "40", "39.4", "41.2", "1",
            80, 4000, "CANDIDATE", "a" * 64, "QUANT_GATE_PASS", "b" * 64,
            320, "0.03", "1.4", "5", True, "UPWARD_TREND", "c" * 64,
            "d" * 64, "e" * 64, "PASS_RESEARCH", risk_hash, "1" * 64,
            reservation_id, True, True, True, "2" * 64, "1", "d" * 64,
        )
        card = recommendation.build_card(item, NOW)
        release = recommendation.release_for_paper(card)
        reservations.reserve(
            self.risk_db, reservation_id, card.card_hash, risk_hash, 80, 4000,
            NOW, NOW + datetime.timedelta(minutes=5),
        )

        report = preflight.attest(preflight.PreflightInput(
            card.card_hash, card.status.value, card.symbol, card.expires_at, "40",
            True, True,
            preflight.AccountSnapshot(
                "paper-api.alpaca.markets", "ACTIVE", False, False, False,
                "200", NOW, "3" * 64,
            ),
            preflight.AssetSnapshot(
                "TEST", True, True, True, "us_equity", NOW, "4" * 64,
            ),
            preflight.ClockSnapshot(
                True, NOW, NOW + datetime.timedelta(hours=1), "5" * 64,
            ),
            preflight.DataHealth("IEX", True, 0, NOW, 5, "6" * 64),
            preflight.LocalBrokerState(0, 0, 0, 0, True, False), quantity=card.quantity,
        ), NOW, False, release, tuple(ch * 64 for ch in "34567"), PERMIT_KEY)
        permit = oms.create_owner_permit(
            release,
            "AUTORIZO PAPER QIE %s" % card.card_hash[:12], NOW, PERMIT_KEY,
        )

        def fake_sender(method, url, headers, body, timeout_seconds):
            del headers, timeout_seconds
            self.assertEqual(method, "POST")
            self.assertEqual(url, "https://paper-api.alpaca.markets/v2/orders")
            payload = json.loads(body.decode("utf-8"))
            self.assertEqual(payload["order_class"], "bracket")
            return client.HttpResponse(200, json.dumps({
                "id": "broker-shadow-1",
                "client_order_id": payload["client_order_id"],
                "status": "accepted",
            }).encode("utf-8"), {})

        state = execution.submit_once(
            release, permit, report, config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True),
            config.Credentials("test-id", "test-secret"), oms, client, preflight,
            lambda actual_release, intent, at: reservations.validate_and_bind(
                self.risk_db, actual_release, intent, at, permit,
            ),
            lambda at: True,
            self.oms_db, fake_sender, NOW, PERMIT_KEY,
        )
        self.assertEqual(state.status, oms.IntentStatus.ACKNOWLEDGED)
        self.assertTrue(reservations.validate_active(
            self.risk_db, release, state.intent, NOW,
        ))

        observability.record(self.audit_db, observability.AuditEvent(
            "shadow-run-1", "execution", "INFO", "PAPER_ACKNOWLEDGED", NOW,
            {"recommendation_hash": card.card_hash,
             "intent_hash": state.intent.intent_hash,
             "broker_order_id": state.broker_order_id},
        ))
        performance.record_recommendation(
            self.performance_db, card.card_hash, "2026-12-01",
            card.status.value, card.strategy_id, "0.08", NOW,
        )
        self.assertEqual(observability.verify(self.audit_db)[1], 1)
        progress = performance.progress(self.performance_db)
        self.assertEqual(progress.recommendations, 1)
        self.assertEqual(progress.certification_sessions_remaining, 59)


if __name__ == "__main__":
    unittest.main()
