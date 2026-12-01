import datetime
import json
import os
import tempfile
import unittest

from _load import load


updates = load("qie-paper", "trade_updates")
oms = load("qie-paper", "oms")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def release():
    return oms.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", "a" * 64, "ORB_LONG_V1",
        "TEST", "LONG", NOW, NOW + datetime.timedelta(minutes=5),
        "40", "39.2", "41.2", "1", 80, 4000, "b" * 64,
        "c" * 64, "reservation", "READY_FOR_OWNER_PAPER_APPROVAL",
    )


class TradeUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = oms.connect(os.path.join(self.temp.name, "oms.sqlite3"))
        item = release()
        permit = oms.create_owner_permit(
            item.recommendation_hash,
            "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW,
        )
        self.intent = oms.build_intent(item, permit, NOW)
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


if __name__ == "__main__":
    unittest.main()
