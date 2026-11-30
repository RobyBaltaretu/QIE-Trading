"""Red-baseline safety contract for QIE.

These expected failures document defects in upstream commit
3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd. They are intentionally separate
from the upstream regression suite and use no network or broker.
"""

import copy
import datetime
import os
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import test_entry as entry_cases  # noqa: E402
import test_risk as risk_cases  # noqa: E402
from _load import load  # noqa: E402


alerts = load("trader-alerts", "alerts")
ticket = load("trader-broker", "ticket")


class RiskSafetyContract(unittest.TestCase):
    @unittest.expectedFailure
    def test_market_entry_already_through_stop_is_blocked(self):
        res = risk_cases.check.check(
            [risk_cases.tsla()], risk_cases.cfg(), prices={"TSLA": 358.00},
            now=risk_cases.at(risk_cases.NOW),
        )
        self.assertEqual(risk_cases.verdicts(res), ["BLOCK"])

    @unittest.expectedFailure
    def test_stale_price_without_plan_entry_fails_closed(self):
        res = risk_cases.check.check(
            [risk_cases.tsla(plan={})], risk_cases.cfg(), prices={"TSLA": 364.00},
            price_times={"TSLA": datetime.datetime(2026, 10, 19, 14, 15)},
            now=risk_cases.at("2026-10-22 10:15"),
        )
        self.assertEqual(risk_cases.verdicts(res), ["BLOCK"])

    @unittest.expectedFailure
    def test_null_windows_do_not_bypass_closed_market(self):
        res = risk_cases.check.check(
            [risk_cases.tsla()],
            risk_cases.cfg(no_entries_before=None, no_entries_after=None),
            now=risk_cases.at("2026-10-31 10:15"),
        )
        self.assertEqual(risk_cases.verdicts(res), ["BLOCK"])

    @unittest.expectedFailure
    def test_unknown_daily_risk_blocks_new_exposure(self):
        state = {"orders": [risk_cases.placed("AAPL", max_loss=None)]}
        res = risk_cases.check.check(
            [risk_cases.tsla()], risk_cases.cfg(), state=state,
            now=risk_cases.at(risk_cases.NOW),
        )
        self.assertEqual(risk_cases.verdicts(res), ["BLOCK"])


class SignalAndApprovalSafetyContract(unittest.TestCase):
    @unittest.expectedFailure
    def test_incomplete_opening_range_cannot_trigger(self):
        doc = copy.deepcopy(entry_cases.doc())
        node = doc["chart"]["result"][0]
        node["timestamp"].pop(0)
        for values in node["indicators"]["quote"][0].values():
            if isinstance(values, list):
                values.pop(0)
        res = entry_cases.at("2026-10-19 10:15", doc)
        self.assertNotEqual(res["status"], "triggered")
        self.assertFalse(res.get("opening_range", {}).get("complete", False))

    @unittest.expectedFailure
    def test_confirmation_naming_foreign_symbol_is_rejected(self):
        accepted, _ = ticket.parse_yes(
            "yes, buy AAPL", risk_cases.tsla(), ["TSLA"]
        )
        self.assertFalse(accepted)

    @unittest.expectedFailure
    def test_flat_by_from_plan_is_not_adjusted_twice(self):
        status = alerts.market_status(alerts.parse_now("2026-11-27 09:56"))
        rule = alerts.rules_from_plan({
            "symbol": "TSLA", "date": "2026-11-27", "stop": 100.0,
            "target": 110.0, "flat_by": "12:55",
        })[-1]
        self.assertEqual(alerts.ring_time(rule, status).strftime("%H:%M"), "12:55")


if __name__ == "__main__":
    unittest.main()
