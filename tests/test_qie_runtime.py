import datetime
import os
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


if __name__ == "__main__":
    unittest.main()
