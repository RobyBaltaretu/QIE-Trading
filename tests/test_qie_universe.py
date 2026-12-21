import datetime
import unittest
from unittest.mock import patch

from _load import load


universe = load("qie-research", "universe")
policy = load("qie-research", "policy")
fx = load("qie-research", "ecb_fx")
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
    def test_ceiling_precedes_volume_ranking_and_rejects_bad_spread(self):
        names = ("AAA", "BBB", "CCC", "DDD", "EEE")
        result = universe.select(tuple(asset(s) for s in names), (
            metric("AAA", "999999999")._replace(last_price_usd="170"),
            metric("BBB")._replace(last_price_usd="150"),
            metric("CCC")._replace(last_price_usd="150.01"),
            metric("DDD", spread="-1"), metric("EEE", spread="0")),
            policy.DEFAULT_POLICY.universe, datetime.datetime(2026, 12, 2, tzinfo=UTC))
        self.assertEqual(result.symbols, ("BBB",))
        self.assertEqual(dict(result.exclusions)["AAA"], ("PRICE_MAX",))
        self.assertEqual(dict(result.exclusions)["DDD"], ("SPREAD",))

    def test_session_requires_observed_inputs_and_valid_ecb(self):
        opened = datetime.datetime(2026, 12, 2, 14, 30, tzinfo=UTC)
        prior = opened - datetime.timedelta(hours=20)
        rate = fx.FxRate(fx.SCHEMA, "USD", "EUR", prior, prior, "0.95", "e"*64)
        snapshot = fx.FxSnapshot(fx.ECB_HISTORY_URL, opened, "f"*64, (rate,))
        args = ((asset("AAA"),), (metric("AAA"),), opened)
        result = universe.select_at_open(*args, opened, snapshot, fx, policy)
        self.assertEqual(result.ceiling_usd, "150.00")
        weaker = snapshot._replace(rates=(rate._replace(quote_per_base="1.10"),))
        self.assertEqual(universe.select_at_open(*args, opened, weaker, fx, policy).ceiling_usd,
                         "136.36")
        stronger = snapshot._replace(rates=(rate._replace(quote_per_base="0.80"),))
        self.assertEqual(universe.select_at_open(*args, opened, stronger, fx, policy).ceiling_usd,
                         "150.00")
        revised = universe.select_at_open(*args, opened, stronger, fx, policy)
        with patch.object(policy, "SYMBOL_MINOR", 12500):
            previous = universe.select_at_open(*args, opened, stronger, fx, policy)
        self.assertEqual(previous.ceiling_usd, revised.ceiling_usd)
        self.assertNotEqual(previous.policy_hash, revised.policy_hash)
        self.assertEqual(result.fx_source_hash, rate.source_hash)
        with self.assertRaises(universe.UniverseError):
            universe.select_at_open(*args, opened + datetime.timedelta(seconds=1), snapshot, fx, policy)
        old = rate._replace(event_at=opened - datetime.timedelta(hours=96))
        with self.assertRaises(fx.EcbFxError):
            universe.select_at_open(*args, opened, snapshot._replace(rates=(old,)), fx, policy)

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

    def test_whole_share_selection_rebuilds_evidence_and_keeps_flags(self):
        default = policy.DEFAULT_POLICY.universe
        row = asset("AAA")._replace(fractionable=False)
        def select(item, rules=default):
            return universe.select((item,), (metric("AAA"),), rules,
                                   datetime.datetime(2026, 12, 2, tzinfo=UTC))
        prior = select(row, default._replace(require_fractionable=True))
        current = select(row)
        self.assertEqual(prior.symbols, ())
        self.assertEqual(current.symbols, ("AAA",))
        self.assertFalse(current.included[0][0].fractionable)
        self.assertNotEqual(prior.policy_hash, current.policy_hash)
        self.assertNotEqual(current.snapshot_hash, select(asset("AAA")).snapshot_hash)
        for flag in ("active", "tradable"):
            self.assertEqual(select(row._replace(**{flag: False})).symbols, ())
        with self.assertRaises(universe.UniverseError):
            select(row._replace(fractionable=None))

    def test_missing_liquidity_is_excluded(self):
        result = universe.select(
            (asset("AAA"),), (), policy.DEFAULT_POLICY.universe,
            datetime.datetime(2026, 12, 2, tzinfo=UTC),
        )
        self.assertEqual(result.symbols, ())
        self.assertIn("LIQUIDITY_MISSING", result.exclusions[0][1])


if __name__ == "__main__":
    unittest.main()
