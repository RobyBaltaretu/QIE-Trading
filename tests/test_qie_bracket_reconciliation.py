import datetime
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


brackets = load("qie-paper", "bracket_reconciliation")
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


class BracketReconciliationTests(unittest.TestCase):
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
        oms.acknowledge(self.connection, self.intent.intent_id, "broker-entry-1", "new", NOW)

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def payload(self):
        base = {
            "symbol": "TEST", "side": "sell", "qty": "1",
            "filled_qty": "0", "filled_avg_price": None,
            "status": "held", "group_id": "group-1",
        }
        target = dict(base, id="broker-target-1", client_order_id="alpaca-target",
                      group_role="take_profit", limit_price="41.2", stop_price=None)
        stop = dict(base, id="broker-stop-1", client_order_id="alpaca-stop",
                    group_role="stop_loss", limit_price=None, stop_price="39.4")
        return {
            "id": "broker-entry-1", "client_order_id": self.intent.client_order_id,
            "symbol": "TEST", "side": "buy", "order_class": "bracket",
            "group_id": "group-1", "group_role": "entry", "legs": [target, stop],
        }

    def test_exact_nested_bracket_binds_both_exit_legs(self):
        state = brackets.apply(self.connection, brackets.parse(self.payload()), oms, NOW)
        self.assertEqual(state.group_id, "group-1")
        self.assertEqual(state.bracket_status, "ENTRY_PENDING")
        self.assertEqual({leg.role for leg in state.bracket_legs},
                         {"take_profit", "stop_loss"})

    def test_wrong_exit_price_or_group_fails_closed(self):
        wrong_price = self.payload()
        wrong_price["legs"][0]["limit_price"] = "99"
        with self.assertRaises(brackets.BracketReconciliationError):
            brackets.apply(self.connection, brackets.parse(wrong_price), oms, NOW)
        wrong_group = self.payload()
        wrong_group["legs"][1]["group_id"] = "foreign"
        with self.assertRaises(brackets.BracketReconciliationError):
            brackets.parse(wrong_group)


if __name__ == "__main__":
    unittest.main()
