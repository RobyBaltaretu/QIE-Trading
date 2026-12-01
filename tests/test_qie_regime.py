import datetime
import unittest

from _load import load


regime = load("qie-research", "regime")
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=datetime.timezone.utc)


def observation(**overrides):
    values = {
        "symbol": "SPY",
        "decision_at": NOW,
        "feature_vector_hash": "a" * 64,
        "symbol_return_20_bps": "40",
        "benchmark_return_20_bps": "20",
        "distance_sma20_bps": "25",
        "realized_vol20_bps": "15",
        "relative_volume20": "1.1",
        "median_dollar_volume_usd": "100000000",
        "spread_bps": "2",
        "catalyst_state": "NONE",
        "catalyst_available_at": None,
    }
    values.update(overrides)
    return regime.RegimeObservation(**values)


class RegimeTests(unittest.TestCase):
    def test_uptrend_is_explainable_and_strategy_specific(self):
        result = regime.classify_regime(observation())
        self.assertEqual(result.primary, regime.PrimaryRegime.UPWARD_TREND)
        self.assertIn("POSITIVE_TREND_CONSENSUS", result.reasons)
        self.assertEqual(
            regime.strategy_compatibility(result, "VWAP_PULLBACK_LONG_V1"),
            regime.StrategyCompatibility.COMPATIBLE,
        )
        self.assertEqual(
            regime.strategy_compatibility(result, "MEAN_REVERSION_LONG_V1"),
            regime.StrategyCompatibility.INCOMPATIBLE,
        )

    def test_sideways_compression_downtrend_and_extreme_are_distinct(self):
        cases = (
            (observation(symbol_return_20_bps="5", distance_sma20_bps="3"), regime.PrimaryRegime.SIDEWAYS),
            (observation(symbol_return_20_bps="5", distance_sma20_bps="3", realized_vol20_bps="7"), regime.PrimaryRegime.COMPRESSION),
            (observation(symbol_return_20_bps="-40", distance_sma20_bps="-25"), regime.PrimaryRegime.DOWNWARD_TREND),
            (observation(realized_vol20_bps="75"), regime.PrimaryRegime.EXTREME_VOLATILITY),
        )
        for item, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(regime.classify_regime(item).primary, expected)

    def test_liquidity_gate_overrides_direction(self):
        result = regime.classify_regime(observation(spread_bps="21"))
        self.assertEqual(result.primary, regime.PrimaryRegime.INSUFFICIENT_LIQUIDITY)
        self.assertEqual(
            regime.strategy_compatibility(result, "ORB_LONG_V1"),
            regime.StrategyCompatibility.UNKNOWN,
        )

    def test_disagreement_and_unknown_catalyst_force_abstention(self):
        result = regime.classify_regime(observation(
            symbol_return_20_bps="40", distance_sma20_bps="-5",
            catalyst_state="UNKNOWN",
        ))
        self.assertEqual(result.primary, regime.PrimaryRegime.UNCERTAIN)
        self.assertEqual(
            regime.strategy_compatibility(result, "ORB_LONG_V1"),
            regime.StrategyCompatibility.UNKNOWN,
        )

    def test_verified_catalyst_must_be_point_in_time(self):
        result = regime.classify_regime(observation(
            catalyst_state="VERIFIED", catalyst_available_at=NOW,
        ))
        self.assertIn("VERIFIED_CATALYST", result.reasons)
        with self.assertRaises(regime.RegimeError):
            regime.classify_regime(observation(
                catalyst_state="VERIFIED",
                catalyst_available_at=NOW + datetime.timedelta(seconds=1),
            ))

    def test_invalid_hash_numeric_and_spec_fail_closed(self):
        with self.assertRaises(regime.RegimeError):
            regime.classify_regime(observation(feature_vector_hash="bad"))
        with self.assertRaises(regime.RegimeError):
            regime.classify_regime(observation(spread_bps="nan"))
        with self.assertRaises(regime.RegimeError):
            regime.classify_regime(
                observation(), regime.DEFAULT_SPEC._replace(extreme_vol_bps="1"),
            )

    def test_result_is_deterministic(self):
        result = regime.classify_regime(observation())
        self.assertEqual(result, regime.classify_regime(observation()))
        self.assertTrue(regime.validate_regime_result(result))
        with self.assertRaises(regime.RegimeError):
            regime.strategy_compatibility(
                result._replace(primary=regime.PrimaryRegime.SIDEWAYS),
                "MEAN_REVERSION_LONG_V1",
            )


if __name__ == "__main__":
    unittest.main()
