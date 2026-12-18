import itertools
import unittest
from decimal import Decimal
from _load import load

capacity = load("docs/audit/multidisciplinary/scripts", "E03_capacity")


class CapacityTests(unittest.TestCase):
    def test_exact_recurrence_matches_exhaustive_real_drawdown(self):
        drawdown = capacity.c.M["quant_metrics"]._max_drawdown
        for limit in (101, 102, 204, 300):
            mass = 0
            for path in itertools.product((148, -102), repeat=8):
                if drawdown([Decimal(v)/100 for v in path]) <= Decimal(limit)/100:
                    wins = path.count(148)
                    mass += 23**wins * 27**(8-wins)
            self.assertEqual(capacity.survival(8, limit), Decimal(mass)/Decimal(50**8))

    def test_plan_and_binary_necessary_conditions(self):
        result = capacity.report()
        self.assertEqual([x["oos"] for x in result["scenarios"]], [189, 252, 315])
        self.assertEqual(result["scenarios"][0]["shortfall"], 111)
        self.assertEqual(result["max_acceptance_at_640"], "0")
        bound = Decimal(result["stressed_dd_survival_at_minimum_fills"])
        self.assertLess(Decimal("0.15412"), bound)
        self.assertLess(bound, Decimal("0.15414"))
        self.assertLess(capacity.survival(315, 1000), bound)
        self.assertEqual(result["status"], "INFEASIBLE")
