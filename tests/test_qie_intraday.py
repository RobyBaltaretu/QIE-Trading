import datetime as dt
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY
from test_qie_paper_execution import NOW, release, permit, oms

shadow = load("qie-paper", "intraday")
OPEN = NOW.replace(hour=14, minute=30)
CLOSE = NOW.replace(hour=21)


class IntradayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "oms.db")
        self.db = oms.connect(self.path)
        self.addCleanup(lambda: self.db.close())
        self.intent = oms.build_intent(release(), permit(release()), NOW, PERMIT_KEY)
        self.key = self.intent.intent_id
        oms.register_intent(self.db, self.intent, NOW)
        oms.mark_submit_started(self.db, self.key, NOW)
        oms.acknowledge(self.db, self.key, "entry-123", "new", NOW)

    def tick(self, at, close=CLOSE, **changes):
        obs = shadow.Observation("TEST", at, "1", "40.001", 0)._replace(**changes)
        return shadow.supervise(self.db, oms, self.key, OPEN, close, at, obs)

    def fill(self):
        oms.record_fill(self.db, self.key, "entry-fill", "1", "40", NOW)
        legs = [dict(role=role, broker_order_id=role, client_order_id="client-" + role,
                     broker_status="new", quantity="1", filled_quantity="0")
                for role in ("take_profit", "stop_loss")]
        oms.sync_bracket(self.db, self.key, "entry-123", "group", legs, NOW)

    def test_expired_entry_cancel_once(self):
        self.assertEqual(self.tick(NOW)[0], "WAIT_ENTRY")
        self.assertEqual(self.tick(self.intent.expires_at), ("CANCEL_ENTRY", {"id": "entry-123"}))
        self.assertEqual(self.tick(self.intent.expires_at)[0], "RECONCILE")

    def test_restart_close_with_confirmation(self):
        self.fill()
        self.assertEqual(self.tick(self.intent.expires_at)[0], "HOLD")
        self.assertEqual(self.tick(CLOSE - dt.timedelta(minutes=10))[0], "HOLD")
        self.db.close()
        self.db = oms.connect(self.path)
        at = oms.flat_by(CLOSE)
        for changes in (dict(position="0"), dict(symbol="OTHER"), dict(other_open_orders=1),
                        dict(observed_at=NOW), dict(bid="NaN")):
            self.assertEqual(self.tick(at, **changes)[0], "RECONCILE")
        for role in ("stop_loss", "take_profit"):
            self.assertEqual(self.tick(at), ("CANCEL_LEG", {"id": role}))
            self.assertEqual(self.tick(at)[0], "RECONCILE")
            oms.record_leg_update(self.db, self.key, "group", role, role, "canceled", at)
        action, order = self.tick(at)
        self.assertEqual(action, "FLAT_BY")
        self.assertEqual((order["qty"], order["limit_price"], order["side"]), ("1", "39.99", "sell"))
        self.db.close()
        self.db = oms.connect(self.path)
        self.assertEqual(self.tick(at), ("RECONCILE", order))
        self.assertEqual(self.tick(at, position="0")[0], "RECONCILE")
        self.assertEqual(self.tick(at, position="0", exit_client_id=order["client_order_id"],
                                   exit_execution_id="exit-1", exit_fill_price="40")[0], "FLAT")

    def test_early_close_target_wins_cancel_race(self):
        self.fill()
        close = CLOSE.replace(hour=18)
        at = oms.flat_by(close)
        self.assertEqual(self.tick(at, close)[0], "CANCEL_LEG")
        oms.record_leg_update(self.db, self.key, "group", "take_profit", "take_profit",
                              "filled", at, "tp-1", "1", "41.2")
        self.assertEqual(self.tick(at, close, position="0")[0], "FLAT")
        self.assertEqual(self.tick(at, close)[0], "RECONCILE")

    def test_missing_confirmation_escalates(self):
        self.fill()
        self.assertEqual(self.tick(CLOSE - dt.timedelta(minutes=2))[0], "KILL_SWITCH")
