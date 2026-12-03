import datetime
import os
import sqlite3
import tempfile
import unittest

from _load import load


runtime = load("qie-paper", "runtime")
oms = load("qie-paper", "oms")
reservations = load("qie-paper", "reservations")
risk = load("qie-paper", "risk_ledger")
audit = load("qie-paper", "observability")
performance = load("qie-paper", "performance")
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=datetime.timezone.utc)


class RuntimeTests(unittest.TestCase):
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
                    NOW + datetime.timedelta(minutes=5), "40", "39.2", "41.2",
                    "1", 80, 4000, "b" * 64, "c" * 64, "reservation",
                    "READY_FOR_OWNER_PAPER_APPROVAL",
                )
                permit = oms.create_owner_permit(
                    release.recommendation_hash,
                    "AUTORIZO PAPER QIE %s" % release.recommendation_hash[:12], NOW,
                )
                intent = oms.build_intent(release, permit, NOW)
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
