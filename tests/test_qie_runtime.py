import datetime
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from _load import load, PERMIT_KEY


runtime = load("qie-paper", "runtime")
operator_cli = load("qie-paper", "operator_cli")
oms = load("qie-paper", "oms")
reservations = load("qie-paper", "reservations")
risk = load("qie-paper", "risk_ledger")
audit = load("qie-paper", "observability")
performance = load("qie-paper", "performance")
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=datetime.timezone.utc)


class RuntimeTests(unittest.TestCase):
    def test_operator_root_ignores_environment_and_refuses_alternate(self):
        fixed = runtime.default_root()
        with tempfile.TemporaryDirectory() as other, mock.patch.dict(
                os.environ, {"LOCALAPPDATA": other, "HOME": other}):
            self.assertEqual(runtime.default_root(), fixed)
            self.assertEqual(runtime.operator_root(None), fixed)
            with self.assertRaisesRegex(runtime.RuntimeError, "alternate"):
                runtime.operator_root(other)

    def test_fresh_risk_file_with_same_policy_cannot_replace_bound_ledger(self):
        with tempfile.TemporaryDirectory() as root:
            item = runtime.open_runtime(root, oms, reservations, risk, audit, performance)
            try:
                risk.activate_kill_switch(item.risk, "test", NOW)
            finally:
                runtime.close_runtime(item)
            path = os.path.join(root, "risk.sqlite3")
            original = path + ".original"
            os.rename(path, original)
            risk.connect(path).close()
            with self.assertRaisesRegex(runtime.RuntimeError, "identity mismatch"):
                runtime.open_runtime(root, oms, reservations, risk, audit, performance)
            with self.assertRaisesRegex(runtime.RuntimeError, "identity mismatch"):
                runtime.open_read_runtime(root)
            os.replace(original, path)
            restored = runtime.open_runtime(root, oms, reservations, risk, audit, performance)
            try:
                self.assertTrue(risk.state(restored.risk, NOW).kill_switch)
            finally:
                runtime.close_runtime(restored)

    def test_owner_gate_stays_closed_pending_replacement_adr(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(operator_cli, "_credentials_ready", return_value=True):
            flags = operator_cli._flags("unused", temporary, {"runtime": runtime}, NOW)
            self.assertTrue(flags["credentials_ready"])
            self.assertFalse(flags["owner_authorized"])

    def test_read_connection_pins_snapshot_without_schema_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "ledger.sqlite3")
            writer = sqlite3.connect(path)
            try:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("CREATE TABLE events(value INTEGER)")
                writer.execute("INSERT INTO events VALUES(1)")
                writer.commit()
                reader = runtime.open_read_connection(path)
                try:
                    self.assertEqual(reader.execute("SELECT value FROM events").fetchall(), [(1,)])
                    writer.execute("INSERT INTO events VALUES(2)")
                    writer.commit()
                    self.assertEqual(reader.execute("SELECT value FROM events").fetchall(), [(1,)])
                    with self.assertRaises(sqlite3.OperationalError):
                        reader.execute("INSERT INTO events VALUES(3)")
                finally:
                    reader.close()
                next_reader = runtime.open_read_connection(path)
                try:
                    self.assertEqual(next_reader.execute("SELECT value FROM events").fetchall(),
                                     [(1,), (2,)])
                finally:
                    next_reader.close()
            finally:
                writer.close()

    def test_legacy_order_activity_blocks_automatic_capital_migration(self):
        with tempfile.TemporaryDirectory() as temporary:
            connection = sqlite3.connect(os.path.join(temporary, "oms.sqlite3"))
            connection.execute("CREATE TABLE paper_oms_events(x INTEGER)")
            connection.execute("INSERT INTO paper_oms_events VALUES(1)")
            connection.commit()
            connection.close()
            with self.assertRaises(runtime.RuntimeError):
                runtime.open_runtime(temporary, oms, reservations, risk, audit,
                                     performance)

    def test_dashboard_verifies_external_anchor_before_projection(self):
        with tempfile.TemporaryDirectory() as root:
            writer = runtime.open_runtime(root, oms, reservations, risk, audit, performance)
            anchor = risk.RiskAnchor(os.path.join(root, "risk.head"), b"x" * 32)
            try:
                risk.bind_anchor(writer.risk, anchor, initialize=True)
                risk.record_settlement(writer.risk, "a" * 64, "2026-12-01", -250, NOW)
                view = runtime.open_read_runtime(root, risk_module=risk, anchor=anchor)
                try:
                    self.assertEqual(risk.state(view.risk, NOW).daily_loss_minor, 250)
                finally:
                    runtime.close_runtime(view)
                writer.risk.execute("DELETE FROM paper_risk_events")
                with self.assertRaises(risk.RiskLedgerError):
                    runtime.open_read_runtime(root, risk_module=risk, anchor=anchor)
            finally:
                runtime.close_runtime(writer)

    def test_dashboard_reader_uses_independent_query_only_connections(self):
        with tempfile.TemporaryDirectory() as temporary:
            writer = runtime.open_runtime(
                temporary, oms, reservations, risk, audit, performance)
            try:
                reader = runtime.open_read_runtime(temporary)
                try:
                    self.assertIsNot(reader.risk, writer.risk)
                    flags = {name: False for name in runtime.EXTERNAL_FLAGS}
                    state = runtime.dashboard_state(
                        reader, flags, NOW, oms, risk, audit, performance)
                    self.assertEqual(state["readiness"], "BLOCKED")
                    self.assertEqual(state["price_ceiling_usd"], 150)
                    self.assertEqual(
                        (state["limits"]["capital_minor"],
                         state["limits"]["symbol_exposure_minor"],
                         state["limits"]["trade_risk_minor"]),
                        (50_000, 12_500, 100),
                    )
                    with self.assertRaises(sqlite3.OperationalError):
                        reader.risk.execute("CREATE TABLE reader_must_not_write(x)")
                finally:
                    runtime.close_runtime(reader)
            finally:
                runtime.close_runtime(writer)

    def test_runtime_projection_is_blocked_until_every_external_gate(self):
        with tempfile.TemporaryDirectory() as temporary:
            item = runtime.open_runtime(
                temporary, oms, reservations, risk, audit, performance,
            )
            try:
                flags = {name: True for name in runtime.EXTERNAL_FLAGS}
                flags["strategy_certified"] = False
                state = runtime.dashboard_state(
                    item, flags, NOW, oms, risk, audit, performance,
                )
                self.assertEqual(state["readiness"], "BLOCKED")
                self.assertEqual(state["mode"], "PAPER_AUTHORIZED_BLOCKED")
                self.assertIn("strategy_certified", state["blockers"])
                flags["strategy_certified"] = True
                ready = runtime.dashboard_state(
                    item, flags, NOW, oms, risk, audit, performance,
                )
                self.assertEqual(ready["readiness"], "READY")
                self.assertEqual(ready["mode"], "PAPER_READY")
            finally:
                runtime.close_runtime(item)

    def test_acknowledged_entry_blocks_until_bracket_is_verified(self):
        with tempfile.TemporaryDirectory() as temporary:
            item = runtime.open_runtime(
                temporary, oms, reservations, risk, audit, performance,
            )
            try:
                release = oms.RecommendationRelease(
                    "qie.recommendation-release.v1", "rec", "a" * 64,
                    "ORB_LONG_V1", "TEST", "LONG", NOW,
                    NOW + datetime.timedelta(minutes=5), "40", "39.4", "41.2",
                    "1", 80, 4000, "b" * 64, "c" * 64, "reservation",
                    "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
                )
                permit = oms.create_owner_permit(
                    release,
                    "AUTORIZO PAPER QIE %s" % release.recommendation_hash[:12], NOW, PERMIT_KEY,
                )
                intent = oms.build_intent(release, permit, NOW, PERMIT_KEY)
                oms.register_intent(item.oms, intent, NOW)
                oms.mark_submit_started(item.oms, intent.intent_id, NOW)
                oms.acknowledge(item.oms, intent.intent_id, "broker-entry-1", "new", NOW)
                flags = {name: True for name in runtime.EXTERNAL_FLAGS}
                state = runtime.dashboard_state(
                    item, flags, NOW, oms, risk, audit, performance,
                )
                self.assertIn("BRACKET_PROTECTION_UNVERIFIED", state["blockers"])
                self.assertEqual(state["oms"]["bracket_issue_count"], 1)
            finally:
                runtime.close_runtime(item)


if __name__ == "__main__":
    unittest.main()
