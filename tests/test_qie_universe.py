import datetime
import unittest

from _load import load


universe = load("qie-research", "universe")
policy = load("qie-research", "policy")
UTC = datetime.timezone.utc


def asset(symbol, leveraged=False):
    return universe.AssetEvidence(
        symbol, "us_equity", "NASDAQ", True, True, True, True,
        leveraged, "TECHNOLOGY", (symbol.lower() + "0" * 64)[:64],
    )


def metric(symbol, volume="50000000", spread="5"):
    return universe.LiquidityEvidence(
        symbol, 65, "25", volume, spread, (symbol.lower() + "1" * 64)[:64],
    )


class UniverseTests(unittest.TestCase):
    def test_policy_filters_and_ranks_without_manual_cherry_pick(self):
        result = universe.select(
            (asset("AAA"), asset("BBB"), asset("LEV", True)),
            (metric("AAA"), metric("BBB", "70000000"), metric("LEV")),
            policy.DEFAULT_POLICY.universe,
            datetime.datetime(2026, 12, 2, tzinfo=UTC),
        )
        self.assertEqual(result.symbols, ("BBB", "AAA"))
        self.assertEqual(result.exclusions[0][0], "LEV")
        self.assertIn("LEVERAGED_OR_INVERSE", result.exclusions[0][1])
        self.assertEqual(len(result.snapshot_hash), 64)

    def test_missing_liquidity_is_excluded(self):
        result = universe.select(
            (asset("AAA"),), (), policy.DEFAULT_POLICY.universe,
            datetime.datetime(2026, 12, 2, tzinfo=UTC),
        )
        self.assertEqual(result.symbols, ())
        self.assertIn("LIQUIDITY_MISSING", result.exclusions[0][1])


if __name__ == "__main__":
    unittest.main()
