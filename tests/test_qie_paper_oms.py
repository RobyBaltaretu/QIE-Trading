import datetime
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


oms = load("qie-paper", "oms")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)
HASH = "a" * 64


def release(**overrides):
    values = {
        "schema_version": "qie.recommendation-release.v1",
        "recommendation_id": "rec-1",
        "recommendation_hash": HASH,
        "strategy_id": "ORB_LONG_V1",
        "symbol": "TEST",
        "side": "LONG",
        "decision_at": NOW,
        "expires_at": NOW + datetime.timedelta(minutes=5),
        "entry_price": "40.00",
        "stop_price": "39.40",
        "target_price": "41.20",
        "quantity": "1",
        "risk_minor": 80, "eur_per_usd": "1", "fx_source_hash": "d" * 64,
        "notional_minor": 4000,
        "certification_hash": "b" * 64,
        "risk_decision_hash": "c" * 64,
        "reservation_id": "reservation-1",
        "status": "READY_FOR_OWNER_PAPER_APPROVAL",
    }
    values.update(overrides)
    return oms.RecommendationRelease(**values)


def permit(item=None):
    item = item or release()
    reply = "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12]
    return oms.create_owner_permit(item, reply, NOW, PERMIT_KEY)


class PaperOmsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = oms.connect(os.path.join(self.temp.name, "oms.sqlite3"))

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def intent(self, item=None):
        item = item or release()
        return oms.build_intent(item, permit(item), NOW, PERMIT_KEY)

    def test_recomputes_even_with_valid_permit(self):
        for changes in (dict(risk_minor=79), dict(notional_minor=3999),
                        dict(eur_per_usd="0.91"), dict(eur_per_usd="NaN"),
                        dict(fx_source_hash=""), dict(stop_price="39.39")):
            with self.subTest(**changes), self.assertRaises(oms.OmsError):
                self.intent(release(**changes))

    def test_permit_cannot_move_to_another_order_with_same_recommendation_hash(self):
        item = release()
        signed = permit(item)
        for changes in (dict(symbol="OTHER"), dict(target_price="41.50"),
                        dict(reservation_id="different"), dict(certification_hash="f" * 64),
                        dict(fx_source_hash="e" * 64), dict(strategy_id="OTHER"),
                        dict(expires_at=NOW + datetime.timedelta(hours=1))):
            with self.subTest(**changes), self.assertRaisesRegex(oms.OmsError, "integrity"):
                oms.build_intent(item._replace(**changes), signed, NOW, PERMIT_KEY)

    def test_old_hash_only_mac_is_invalid(self):
        import hmac
        item = release()
        signed = permit(item)
        payload = oms._canonical(dict(recommendation_hash=item.recommendation_hash,
                                      approved_at=signed.approved_at, expires_at=signed.expires_at,
                                      nonce=signed.nonce)).encode()
        old = hmac.new(PERMIT_KEY, b"QIE/owner-permit/v2:" + payload, "sha256").hexdigest()
        with self.assertRaisesRegex(oms.OmsError, "integrity"):
            oms.build_intent(item, signed._replace(approval_hash=old), NOW, PERMIT_KEY)

    def test_exact_owner_permit_and_whole_share_bracket(self):
        item = release()
        with self.assertRaises(oms.OmsError):
            oms.create_owner_permit(item, "yes", NOW, PERMIT_KEY)
        intent = self.intent(item)
        payload = oms.alpaca_bracket_payload(intent)
        self.assertEqual(payload["order_class"], "bracket")
        self.assertEqual(payload["client_order_id"], intent.client_order_id)
        self.assertFalse(payload["extended_hours"])

    def test_adr_0009_price_cap_and_unrounded_eur_budget(self):
        item = release(entry_price="150", stop_price="149.5", target_price="151",
                       eur_per_usd="0.8", risk_minor=55, notional_minor=12000)
        self.assertEqual(self.intent(item).quantity, "1")
        with self.assertRaises(oms.OmsError):
            self.intent(item._replace(entry_price="150.01", stop_price="149.51",
                                      target_price="151.01", notional_minor=12001))
        with self.assertRaises(oms.OmsError):
            self.intent(item._replace(entry_price="125", stop_price="124.5", target_price="126",
                                      eur_per_usd="1.00001", risk_minor=68, notional_minor=12500))

    def test_fractional_or_limit_breach_fails_closed(self):
        for item in (
                release(quantity="0.5"), release(quantity="2"),
                release(risk_minor=101),
                release(notional_minor=12_501), release(side="SHORT")):
            with self.subTest(item=item):
                with self.assertRaises(oms.OmsError):
                    self.intent(item)

    def test_minimum_reward_risk_and_intraday_flat_deadline(self):
        with self.assertRaises(oms.OmsError):
            self.intent(release(target_price="40.59"))
        self.assertEqual(oms.flat_by(datetime.datetime(2026, 12, 1, 21, tzinfo=UTC)),
                         datetime.datetime(2026, 12, 1, 20, 55, tzinfo=UTC))
        self.assertEqual(oms.flat_by(datetime.datetime(2026, 11, 27, 18, tzinfo=UTC)),
                         datetime.datetime(2026, 11, 27, 17, 55, tzinfo=UTC))
        with self.assertRaises(oms.OmsError):
            oms.flat_by(datetime.datetime(2026, 12, 1, 21))

    def test_submit_unknown_reconciles_by_same_intent(self):
        intent = self.intent()
        oms.register_intent(self.connection, intent, NOW)
        oms.mark_submit_started(self.connection, intent.intent_id, NOW)
        oms.mark_submission_unknown(self.connection, intent.intent_id, NOW, "TimeoutError")
        self.assertEqual(oms.get_state(self.connection, intent.intent_id).status,
                         oms.IntentStatus.SUBMISSION_UNKNOWN)
        oms.acknowledge(self.connection, intent.intent_id, "broker-1", "new", NOW)
        state = oms.get_state(self.connection, intent.intent_id)
        self.assertEqual(state.status, oms.IntentStatus.ACKNOWLEDGED)
        self.assertEqual(state.broker_order_id, "broker-1")

    def test_partial_fills_are_aggregated_and_execution_ids_deduplicated(self):
        intent = self.intent()
        oms.register_intent(self.connection, intent, NOW)
        oms.mark_submit_started(self.connection, intent.intent_id, NOW)
        oms.acknowledge(self.connection, intent.intent_id, "broker-1", "new", NOW)
        oms.record_fill(self.connection, intent.intent_id, "exec-1", "0.5", "40", NOW)
        self.assertEqual(oms.get_state(self.connection, intent.intent_id).status,
                         oms.IntentStatus.PARTIALLY_FILLED)
        with self.assertRaises(oms.OmsError):
            oms.record_fill(self.connection, intent.intent_id, "exec-1", "0.5", "40", NOW)
        oms.record_fill(self.connection, intent.intent_id, "exec-2", "0.5", "40.2", NOW)
        state = oms.get_state(self.connection, intent.intent_id)
        self.assertEqual(state.status, oms.IntentStatus.FILLED)
        self.assertEqual(state.filled_quantity, "1.0")
        self.assertEqual(state.average_fill_price, "40.1")

    def test_duplicate_register_tamper_and_invalid_transition_fail(self):
        intent = self.intent()
        oms.register_intent(self.connection, intent, NOW)
        with self.assertRaises(oms.OmsError):
            oms.register_intent(self.connection, intent, NOW)
        with self.assertRaises(oms.OmsError):
            oms.record_fill(self.connection, intent.intent_id, "exec", "1", "40", NOW)
        self.connection.execute(
            "UPDATE paper_oms_events SET payload_json = ? WHERE intent_id = ?",
            ("{}", intent.intent_id),
        )
        with self.assertRaises(oms.OmsError):
            oms.get_state(self.connection, intent.intent_id)

    def test_expired_permit_or_recommendation_fails(self):
        item = release(expires_at=NOW - datetime.timedelta(seconds=1))
        with self.assertRaises(oms.OmsError):
            oms.build_intent(item, permit(item), NOW, PERMIT_KEY)

    def test_tampered_permit_and_terminal_state_regression_fail(self):
        item = release()
        tampered = permit(item)._replace(expires_at=NOW + datetime.timedelta(minutes=10))
        with self.assertRaises(oms.OmsError):
            oms.build_intent(item, tampered, NOW, PERMIT_KEY)
        intent = self.intent()
        oms.register_intent(self.connection, intent, NOW)
        oms.mark_submit_started(self.connection, intent.intent_id, NOW)
        oms.acknowledge(self.connection, intent.intent_id, "broker-1", "filled", NOW)
        with self.assertRaises(oms.OmsError):
            oms.reconcile(self.connection, intent.intent_id, "broker-1", "new", NOW)

    def test_public_forgery_and_wrong_key_are_rejected(self):
        item = release()
        signed = permit(item)
        with self.assertRaises(oms.OmsError):
            oms.build_intent(item, signed, NOW, b"wrong-key" * 4)
        with self.assertRaises(oms.OmsError):
            oms.build_intent(item, signed._replace(nonce="f" * 32), NOW, PERMIT_KEY)
        with self.assertRaises(oms.OmsError):
            oms.build_intent(item, signed._replace(approval_hash="a" * 64), NOW, PERMIT_KEY)


if __name__ == "__main__":
    unittest.main()
