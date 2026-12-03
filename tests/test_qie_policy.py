import unittest

from _load import load


policy = load("qie-research", "policy")


class OwnerApprovedPolicy(unittest.TestCase):
    def test_default_policy_is_valid_and_immutable(self):
        self.assertTrue(policy.validate_policy(policy.DEFAULT_POLICY))
        self.assertEqual(policy.DEFAULT_POLICY.project_name, "Quant Intelligence Engine (QIE)")
        with self.assertRaises(AttributeError):
            policy.DEFAULT_POLICY.mode = "LIVE"

    def test_capital_and_risk_limits_are_exact_minor_units(self):
        risk = policy.DEFAULT_POLICY.risk
        self.assertEqual(
            (
                risk.capital_minor,
                risk.max_trade_risk_minor,
                risk.max_open_risk_minor,
                risk.max_daily_loss_minor,
                risk.max_weekly_loss_minor,
                risk.drawdown_pause_minor,
                risk.hard_drawdown_stop_minor,
            ),
            (100_000, 500, 1_000, 1_500, 3_000, 5_000, 10_000),
        )
        self.assertFalse(risk.allow_short)
        self.assertFalse(risk.allow_margin)
        self.assertFalse(risk.allow_overnight)
        self.assertEqual((risk.max_gross_exposure_bps,
                          risk.max_symbol_exposure_bps,
                          risk.max_sector_exposure_bps),
                         (8_000, 7_500, 8_000))
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                schema_version="qie.research-policy.v1"))
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                risk=risk._replace(max_trade_risk_minor=501)))

    def test_zero_budget_and_live_endpoint_are_fail_closed(self):
        provider = policy.DEFAULT_POLICY.provider
        self.assertEqual(provider.external_budget_eur_monthly, 0)
        self.assertFalse(provider.allow_paid_fallback)
        self.assertFalse(provider.allow_live_endpoint)
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                provider=provider._replace(allow_paid_fallback=True),
            ))
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                provider=provider._replace(allow_live_endpoint=True),
            ))

    def test_universe_is_bounded_by_verified_free_stream_capacity(self):
        universe = policy.DEFAULT_POLICY.universe
        provider = policy.DEFAULT_POLICY.provider
        self.assertLessEqual(universe.max_symbols, provider.max_stream_symbols)
        self.assertTrue(universe.require_fractionable)
        self.assertFalse(universe.allow_otc)
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                universe=universe._replace(max_symbols=provider.max_stream_symbols + 1),
            ))

    def test_relaxed_risk_or_asset_exclusions_are_rejected(self):
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                risk=policy.DEFAULT_POLICY.risk._replace(allow_margin=True),
            ))
        with self.assertRaises(policy.PolicyError):
            policy.validate_policy(policy.DEFAULT_POLICY._replace(
                universe=policy.DEFAULT_POLICY.universe._replace(allow_penny_stocks=True),
            ))


if __name__ == "__main__":
    unittest.main()
