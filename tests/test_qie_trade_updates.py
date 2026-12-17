import datetime
import json
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


updates = load("qie-paper", "trade_updates")
oms = load("qie-paper", "oms")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def release():
    return oms.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", "a" * 64, "ORB_LONG_V1",
        "TEST", "LONG", NOW, NOW + datetime.timedelta(minutes=5),
        "40", "39.4", "41.2", "1", 80, 4000, "b" * 64,
        "c" * 64, "reservation", "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
    )


class TradeUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = oms.connect(os.path.join(self.temp.name, "oms.sqlite3"))
        item = release()
        permit = oms.create_owner_permit(
            item.recommendation_hash,
            "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW, PERMIT_KEY,
        )
        self.intent = oms.build_intent(item, permit, NOW, PERMIT_KEY)
        oms.register_intent(self.connection, self.intent, NOW)
        oms.mark_submit_started(self.connection, self.intent.intent_id, NOW)
        oms.acknowledge(self.connection, self.intent.intent_id, "broker-1", "new", NOW)

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def message(self, event="fill", execution_id="exec-1"):
        return json.dumps({"stream": "trade_updates", "data": {
            "event": event, "execution_id": execution_id,
            "timestamp": "2026-12-01T15:00:00Z", "qty": "1", "price": "40",
            "order": {"id": "broker-1", "client_order_id": self.intent.client_order_id,
                      "status": "filled" if event == "fill" else event,
                      "updated_at": "2026-12-01T15:00:00Z"},
        }})

    def test_missing_first_fill_uses_cumulative_then_late_execution_once(self):
        message = json.loads(self.message(execution_id="last"))
        data = message["data"]
        data.update(qty="0.5", price="40")
        data["order"].update(filled_qty="1", filled_avg_price="39.90")
        state = updates.apply(self.connection, updates.parse(message), oms)
        self.assertEqual((state.status, state.filled_quantity, state.average_fill_price),
                         (oms.IntentStatus.FILLED, "1", "39.90"))
        self.assertEqual(state.execution_ids, ("last",))
        data.update(event="partial_fill", execution_id="first", price="39.80")
        data["order"].update(status="partially_filled", filled_qty="0.5", filled_avg_price="39.80")
        state = updates.apply(self.connection, updates.parse(message), oms)
        self.assertEqual((state.status, state.filled_quantity, state.execution_ids),
                         (oms.IntentStatus.FILLED, "1", ("last", "first")))

    def test_contradictory_cumulative_does_not_mutate_history(self):
        original = oms.verify_chain(self.connection, self.intent.intent_id)
        for qty, avg in (("2", "40"), ("0.5", "40"), ("1", None), ("1", "39")):
            message = json.loads(self.message())
            message["data"]["order"].update(filled_qty=qty, filled_avg_price=avg)
            with self.assertRaises((oms.OmsError, updates.TradeUpdateError)):
                updates.apply(self.connection, updates.parse(message), oms)
            self.assertEqual(original, oms.verify_chain(self.connection, self.intent.intent_id))

    def test_first_broker_ack_and_fill_are_atomic(self):
        db = oms.connect(":memory:")
        self.addCleanup(db.close)
        key = self.intent.intent_id
        oms.register_intent(db, self.intent, NOW)
        oms.mark_submit_started(db, key, NOW)
        before = oms.verify_chain(db, key)
        message = json.loads(self.message())
        message["data"]["order"].update(filled_qty="1", filled_avg_price="39")
        with self.assertRaises(oms.OmsError):
            updates.apply(db, updates.parse(message), oms)
        self.assertEqual(oms.verify_chain(db, key), before)
        state = updates.apply(db, updates.parse(self.message()), oms)
        self.assertEqual((state.broker_order_id, state.status), ("broker-1", oms.IntentStatus.FILLED))
        self.assertEqual(oms.verify_chain(db, key)[1], before[1] + 1)

    def test_fill_updates_exact_oms_intent(self):
        parsed = updates.parse(self.message())
        state = updates.apply(self.connection, parsed, oms)
        self.assertEqual(state.status, oms.IntentStatus.FILLED)
        self.assertEqual(state.execution_ids, ("exec-1",))
        self.assertEqual(oms.find_by_client_order_id(
            self.connection, self.intent.client_order_id).intent.intent_id,
            self.intent.intent_id,
        )

    def test_foreign_or_duplicate_update_fails_closed(self):
        foreign = json.loads(self.message())
        foreign["data"]["order"]["client_order_id"] = "foreign"
        with self.assertRaises(updates.TradeUpdateError):
            updates.parse(foreign)
        parsed = updates.parse(self.message())
        updates.apply(self.connection, parsed, oms)
        with self.assertRaises(Exception):
            updates.apply(self.connection, parsed, oms)

    def test_verified_bracket_leg_is_grouped_and_closes_position(self):
        oms.reconcile(self.connection, self.intent.intent_id, "broker-1", "filled", NOW)
        oms.record_fill(self.connection, self.intent.intent_id, "entry-exec", "1", "40", NOW)
        oms.sync_bracket(self.connection, self.intent.intent_id, "broker-1", "group-1", [
            {"role": "take_profit", "broker_order_id": "target-1",
             "client_order_id": "alpaca-target", "broker_status": "new",
             "quantity": "1", "filled_quantity": "0", "average_fill_price": None},
            {"role": "stop_loss", "broker_order_id": "stop-1",
             "client_order_id": "alpaca-stop", "broker_status": "new",
             "quantity": "1", "filled_quantity": "0", "average_fill_price": None},
        ], NOW)
        message = json.loads(self.message())
        message["data"]["order"].update({
            "id": "target-1", "client_order_id": "alpaca-target",
            "group_id": "group-1", "group_role": "take_profit",
        })
        state = updates.apply(self.connection, updates.parse(message), oms)
        self.assertEqual(state.bracket_status, "CLOSED")
        self.assertEqual({leg.role: leg.filled_quantity for leg in state.bracket_legs}[
            "take_profit"], "1")

    def test_unverified_or_wrong_leg_cannot_mutate_parent(self):
        message = json.loads(self.message())
        message["data"]["order"].update({
            "id": "target-1", "client_order_id": "alpaca-target",
            "group_id": "unknown", "group_role": "take_profit",
        })
        with self.assertRaises(Exception):
            updates.apply(self.connection, updates.parse(message), oms)


if __name__ == "__main__":
    unittest.main()
