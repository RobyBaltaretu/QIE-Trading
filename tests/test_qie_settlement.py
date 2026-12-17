import datetime as dt
from types import SimpleNamespace
import unittest

from _load import load, PERMIT_KEY
from test_qie_paper_execution import NOW, release, permit, oms
from test_qie_sizing import fx, sizing

risk = load("qie-paper", "risk_ledger")
reservations = load("qie-paper", "reservations")
settlement = load("qie-paper", "settlement")


class SettlementTests(unittest.TestCase):
    def prepared(self):
        db = SimpleNamespace(oms=oms.connect(":memory:"), risk=risk.connect(":memory:"),
                             reservations=reservations.connect(":memory:"))
        for conn in vars(db).values():
            self.addCleanup(conn.close)
        modules = dict(oms=oms, risk_ledger=risk, reservations=reservations, sizing=sizing)
        rid = reservations.derive_reservation_id("rec", "c" * 64)
        item = release()._replace(reservation_id=rid)
        intent = oms.build_intent(item, permit(item), NOW, PERMIT_KEY)
        key = intent.intent_id
        reservations.reserve(db.reservations, rid, item.recommendation_hash,
                             item.risk_decision_hash, 80, 4000, NOW, item.expires_at)
        reservations.bind_intent(db.reservations, rid, intent.intent_hash, NOW)
        oms.register_intent(db.oms, intent, NOW)
        oms.mark_submit_started(db.oms, key, NOW)
        oms.acknowledge(db.oms, key, "entry-123", "new", NOW)
        oms.reconcile(db.oms, key, "entry-123", "filled", NOW, "1", "40")
        legs = [dict(role=role, broker_order_id=role, client_order_id="client-" + role,
                     broker_status="new", quantity="1", filled_quantity="0")
                for role in ("take_profit", "stop_loss")]
        oms.sync_bracket(db.oms, key, "entry-123", "group", legs, NOW)
        rate = fx(event_at=NOW, available_at=NOW, quote_per_base="1")
        return db, modules, rid, key, rate

    def test_split_exit_requires_every_fill_and_books_once(self):
        db, modules, rid, key, rate = self.prepared()
        oms.record_leg_update(db.oms, key, "group", "stop_loss", "stop_loss",
                              "partially_filled", NOW, "first", "0.4", "39.10")
        self.assertEqual(settlement.mark_minor(oms.get_state(db.oms, key), "39.50",
                                               NOW, NOW, rate, sizing), -30)
        self.assertEqual(settlement.settle(db, modules, key, None, NOW), "PENDING")
        self.assertFalse(risk.state(db.risk, NOW).execution_allowed)
        with self.assertRaisesRegex(oms.OmsError, "combined exit"):
            oms.record_leg_update(db.oms, key, "group", "take_profit", "take_profit",
                                  "filled", NOW, "unexpected", "1", "41")
        oms.record_leg_update(db.oms, key, "group", "stop_loss", "stop_loss",
                              "filled", NOW, "last", "0.6", "39.15")
        with self.assertRaisesRegex(reservations.PaperReservationError, "settlement"):
            reservations.release(db.reservations, rid, closed_intent=oms.get_state(db.oms, key).intent,
                                 runtime=db, modules=modules)
        first = settlement.Evidence("first", rate, 2, "0", NOW)
        last = settlement.Evidence("last", rate, 3, "0", NOW)
        for incomplete in (last, (last, first), (first, last._replace(position_qty="0.1"))):
            self.assertEqual(settlement.settle(db, modules, key, incomplete, NOW), "PENDING")
            self.assertFalse(risk.state(db.risk, NOW).execution_allowed)
        self.assertEqual(settlement.settle(db, modules, key, (first, last), NOW), "SETTLED")
        self.assertEqual(settlement.settle(db, modules, key, (first, last), NOW), "ALREADY_SETTLED")
        self.assertEqual(risk.state(db.risk, NOW).daily_loss_minor, 92)
        with self.assertRaises(ValueError):
            settlement.settle(db, modules, key, (first._replace(fees_eur_minor=1), last), NOW)
        with self.assertRaisesRegex(risk.RiskLedgerError, "already settled"):
            risk.record_settlement(db.risk, "b" * 64, "2026-12-01", -100, NOW,
                                   execution_id="first", details={"intent": "other"})
        self.assertEqual(risk.state(db.risk, NOW).daily_loss_minor, 92)

    def test_loss_pending_replay_and_release(self):
        db, modules, rid, key, rate = self.prepared()
        self.assertEqual(settlement.mark_minor(oms.get_state(db.oms, key), "39.50",
                                               NOW, NOW, rate, sizing), -50)
        oms.record_leg_update(db.oms, key, "group", "stop_loss", "stop_loss",
                              "filled", NOW, "exit-1", "1", "39.13")
        self.assertEqual(settlement.settle(db, modules, key, None, NOW), "PENDING")
        self.assertFalse(risk.state(db.risk, NOW).execution_allowed)
        with self.assertRaises(reservations.PaperReservationError):
            reservations.release(db.reservations, rid)
        evidence = settlement.Evidence("exit-1", rate, 5, "0", NOW)
        later = NOW + dt.timedelta(seconds=1)
        with self.assertRaises(sizing.SizingError):
            settlement.settle(db, modules, key, evidence._replace(
                fx_rate=rate._replace(available_at=later)), later)
        self.assertEqual(settlement.settle(db, modules, key, evidence, later), "SETTLED")
        self.assertEqual(settlement.settle(db, modules, key, evidence, later), "ALREADY_SETTLED")
        with self.assertRaises(ValueError):
            settlement.settle(db, modules, key, evidence._replace(fees_eur_minor=0), later)
        self.assertEqual(risk.state(db.risk, later).daily_loss_minor, 92)
        self.assertTrue(risk.state(db.risk, later).execution_allowed)
        self.assertEqual(db.reservations.execute(
            "SELECT status FROM paper_risk_reservations").fetchone()[0], "RELEASED")
        risk.record_settlement(db.risk, "b" * 64, "2026-12-01", -208, later)
        self.assertIn("DAILY_LOSS_STOP", risk.state(db.risk, later).reasons)
