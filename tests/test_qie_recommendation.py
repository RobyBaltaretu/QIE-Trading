import datetime
import unittest

from _load import load, PERMIT_KEY


recommendation = load("qie-paper", "recommendation")
oms = load("qie-paper", "oms")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def item(**overrides):
    values = {
        "recommendation_id": "rec-1", "strategy_id": "ORB_LONG_V1",
        "symbol": "TEST", "side": "LONG", "decision_at": NOW,
        "expires_at": NOW + datetime.timedelta(minutes=5),
        "entry_price": "40", "stop_price": "39.4", "target_price": "41.2",
        "quantity": "1", "risk_minor": 80, "eur_per_usd": "1", "fx_source_hash": "d" * 64, "notional_minor": 4000,
        "signal_status": "CANDIDATE", "signal_hash": "a" * 64,
        "certification_outcome": "QUANT_GATE_PASS", "certification_hash": "b" * 64,
        "effective_trades": 320, "ci_lower_net_r": "0.03", "profit_factor": "1.4",
        "maximum_drawdown_r": "5", "cost_stress_passed": True,
        "regime": "UPWARD_TREND", "regime_hash": "c" * 64,
        "market_snapshot_hash": "d" * 64, "feature_vector_hash": "e" * 64,
        "risk_verdict": "PASS_RESEARCH", "risk_decision_hash": "f" * 64,
        "sizing_hash": "1" * 64, "reservation_id": "reservation-1",
        "data_fresh": True, "session_open": True,
        "paper_program_authorized": True, "paper_authorization_hash": "2" * 64,
    }
    values.update(overrides)
    return recommendation.RecommendationInput(**values)


class RecommendationTests(unittest.TestCase):
    def test_complete_evidence_produces_release_compatible_with_oms(self):
        card = recommendation.build_card(item(), NOW)
        self.assertEqual(card.status, recommendation.RecommendationStatus.READY_FOR_OWNER_PAPER_APPROVAL)
        self.assertTrue(recommendation.validate_card(card))
        release = recommendation.release_for_paper(card)
        reply = "AUTORIZO PAPER QIE %s" % release.recommendation_hash[:12]
        permit = oms.create_owner_permit(release.recommendation_hash, reply, NOW, PERMIT_KEY)
        intent = oms.build_intent(release, permit, NOW, PERMIT_KEY)
        self.assertEqual(intent.symbol, "TEST")

    def test_every_hard_gate_produces_no_trade(self):
        cases = (
            ("paper_program_authorized", False, "PAPER_PROGRAM_NOT_AUTHORIZED"),
            ("paper_authorization_hash", None, "PAPER_AUTHORIZATION_PROVENANCE_INVALID"),
            ("certification_outcome", "REJECT", "STRATEGY_NOT_CERTIFIED"),
            ("data_fresh", False, "DATA_STALE"),
            ("risk_minor", 79, "AMOUNT_MISMATCH"),
            ("notional_minor", 3999, "AMOUNT_MISMATCH"),
            ("eur_per_usd", "0.91", "AMOUNT_MISMATCH"),
            ("risk_minor", 501, "RISK_LIMIT_EXCEEDED"),
            ("notional_minor", 75_001, "SYMBOL_LIMIT_EXCEEDED"),
            ("quantity", "0.5", "WHOLE_SHARE_REQUIRED"),
            ("quantity", "2", "ONE_SHARE_LIMIT"),
        )
        for field, value, reason in cases:
            with self.subTest(field=field):
                card = recommendation.build_card(item(**{field: value}), NOW)
                self.assertEqual(card.status, recommendation.RecommendationStatus.NO_TRADE)
                self.assertIn(reason, card.reasons)
                with self.assertRaises(recommendation.RecommendationError):
                    recommendation.release_for_paper(card)

    def test_tamper_and_expired_card_fail_closed(self):
        card = recommendation.build_card(item(), NOW)
        with self.assertRaises(recommendation.RecommendationError):
            recommendation.validate_card(card._replace(risk_minor=1))
        with self.assertRaises(recommendation.RecommendationError):
            recommendation.build_card(item(), NOW + datetime.timedelta(minutes=6))


if __name__ == "__main__":
    unittest.main()
