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

    def loop(self, start, close, observations, after_tick, limit=400):
        class Clock:
            elapsed = 0

            def is_set(self):
                return self.elapsed >= limit

            def wait(self, seconds):
                after_tick(start + dt.timedelta(seconds=self.elapsed))
                self.elapsed += seconds

        timer = Clock()
        return shadow.run_session(
            self.db, oms, OPEN, close, observations, timer,
            clock=lambda: start + dt.timedelta(seconds=timer.elapsed),
            monotonic=lambda: timer.elapsed)

    def test_continuous_expiry_and_stalled_restart(self):
        start = self.intent.expires_at - dt.timedelta(seconds=1)
        self.assertEqual(self.loop(start, CLOSE, {}, lambda _: None, 3), "STOPPED")
        row = self.db.execute("SELECT action,created_at FROM shadow_actions").fetchone()
        self.assertEqual(row, ("CANCEL_ENTRY", self.intent.expires_at.isoformat()))
        self.db.close()
        self.db = oms.connect(self.path)
        self.assertEqual(self.loop(start + dt.timedelta(seconds=9), CLOSE, {}, lambda _: None), "BLOCKED")
        self.assertEqual(self.loop(start, CLOSE, {}, lambda _: None), "BLOCKED")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM shadow_actions").fetchone()[0], 1)

    def test_continuous_simulated_flat_by_and_fresh_confirmation(self):
        import json
        self.fill()
        close = CLOSE.replace(hour=18)
        at = oms.flat_by(close)
        cache = {self.key: shadow.Observation("TEST", at, "1", "40", 0)}
        seen = []

        def simulate(now):
            for action, payload in self.db.execute(
                    "SELECT action,payload FROM shadow_actions WHERE created_at=?", (now.isoformat(),)).fetchall():
                seen.append(action)
                data = json.loads(payload)
                if action == "CANCEL_LEG":
                    role = data["id"]
                    oms.record_leg_update(self.db, self.key, "group", role, role, "canceled", now)
                if action == "FLAT_BY":
                    cache[self.key] = cache[self.key]._replace(
                        position="0", exit_client_id=data["client_order_id"],
                        exit_execution_id="exit", exit_fill_price="40", exit_fill_qty="1")
            cache[self.key] = cache[self.key]._replace(observed_at=now)

        self.assertEqual(self.loop(at, close, cache, simulate), "COMPLETE")
        self.assertEqual(seen, ["CANCEL_LEG", "CANCEL_LEG", "FLAT_BY", "FLAT"])
        self.assertEqual(cache[self.key].position, "0")

    def test_no_observation_blocks_by_two_minutes_to_close(self):
        self.fill()
        start = CLOSE - dt.timedelta(seconds=121)
        self.assertEqual(self.loop(start, CLOSE, {}, lambda _: None), "BLOCKED")
        self.assertEqual(self.db.execute("SELECT action FROM shadow_actions").fetchone()[0], "KILL_SWITCH")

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
                                   exit_execution_id="exit-1", exit_fill_price="40", exit_fill_qty="1")[0], "FLAT")

    def test_early_close_target_wins_cancel_race(self):
        self.fill()
        close = CLOSE.replace(hour=18)
        at = oms.flat_by(close)
        self.assertEqual(self.tick(at, close)[0], "CANCEL_LEG")
        oms.record_leg_update(self.db, self.key, "group", "take_profit", "take_profit",
                              "filled", at, "tp-1", "1", "41.2")
        self.assertEqual(self.tick(at, close, position="0")[0], "FLAT")
        self.assertEqual(self.tick(at, close)[0], "RECONCILE")

    def test_own_exit_accounting_replay_and_competing_fill(self):
        from test_qie_sizing import fx, sizing
        settlement = load("qie-paper", "settlement")
        self.fill()
        at = oms.flat_by(CLOSE)
        for role in ("stop_loss", "take_profit"):
            self.tick(at)
            oms.record_leg_update(self.db, self.key, "group", role, role, "canceled", at)
        action, order = self.tick(at)
        self.assertEqual(action, "FLAT_BY")
        obs = dict(position="0", exit_client_id=order["client_order_id"],
                   exit_execution_id="close1", exit_fill_price="39.99")
        self.assertEqual(self.tick(at, **obs)[0], "RECONCILE")
        self.assertEqual(self.tick(at, **obs, exit_fill_qty="1")[0], "FLAT")
        evidence = settlement.Evidence("close1", fx(event_at=at, available_at=at,
                                        quote_per_base="1"), 5, "0", at)
        def account(e):
            return settlement.settle_shadow_close(self.db, oms, self.key, e, sizing, at)
        for change in (dict(position_qty="1"), dict(execution_id="other"), dict(fees_eur_minor=-1)):
            with self.assertRaises(ValueError):
                account(evidence._replace(**change))
        self.assertEqual(account(evidence), -6)
        self.db.close()
        self.db = oms.connect(self.path)
        self.assertEqual(account(evidence), -6)
        with self.assertRaises(ValueError):
            account(evidence._replace(fees_eur_minor=0))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM shadow_settlements").fetchone()[0], 1)
        oms.record_leg_update(self.db, self.key, "group", "stop_loss", "stop_loss",
                              "filled", at, "late-stop", "1", "39.40")
        self.assertEqual(self.tick(at, position="0")[0], "KILL_SWITCH")
        with self.assertRaises(ValueError):
            account(evidence)

    def test_missing_confirmation_escalates(self):
        self.fill()
        self.assertEqual(self.tick(CLOSE - dt.timedelta(minutes=2))[0], "KILL_SWITCH")
