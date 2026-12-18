import unittest

from _load import load


cert = load("qie-research", "certification")
HASH = "a" * 64


def metric(name="fold-1", trades=80, **overrides):
    values = {
        "fold_id": name,
        "effective_trades": trades,
        "net_expectancy_r": "0.12",
        "ci_lower_r": "0.03",
        "ci_upper_r": "0.21",
        "profit_factor": "1.45",
        "max_drawdown_r": "5",
        "cost_stress_pass": True,
        "parameter_stability_pass": True,
    }
    values.update(overrides)
    return cert.FoldEvidence(**values)


def evidence(**overrides):
    values = {
        "schema_version": cert.EVIDENCE_SCHEMA,
        "strategy_id": "ORB",
        "strategy_version": "1.0.0",
        "experiment_id": "experiment-1",
        "protocol_hash": HASH,
        "data_hash": "b" * 64,
        "code_hash": "c" * 64,
        "config_hash": "d" * 64,
        "hypothesis_index": 1,
        "adjusted_alpha": "0.0025",
        "folds": (metric("fold-1"), metric("fold-2"), metric("fold-3")),
        "holdout": metric("holdout"),
        "holdout_evaluations": 1,
        "negative_results_recorded": True,
    }
    values.update(overrides)
    return cert.StrategyEvidence(**values)


class CertificationGates(unittest.TestCase):
    def test_failed_development_fold_rejects_without_consuming_holdout(self):
        failed = metric("fold-1", net_expectancy_r="-0.01", ci_lower_r="-0.10")
        result = cert.evaluate_strategy(evidence(
            folds=(failed,), holdout=None, holdout_evaluations=0,
        ))
        self.assertEqual(result.outcome, cert.GateOutcome.REJECT)
        self.assertIn(cert.GateReason.EXPECTANCY_NOT_POSITIVE, result.reasons)

    def test_structurally_sufficient_synthetic_evidence_only_passes_quant_gate(self):
        result = cert.evaluate_strategy(evidence())
        self.assertEqual(result.outcome, cert.GateOutcome.QUANT_GATE_PASS)
        self.assertTrue(result.quantitative_gate_passed)
        self.assertFalse(result.paper_authorized)
        self.assertFalse(result.live_authorized)
        self.assertEqual(result.total_effective_trades, 320)

    def test_nonpositive_ci_or_low_profit_factor_rejects(self):
        cases = (
            (metric("holdout", ci_lower_r="0"), cert.GateReason.CONFIDENCE_INTERVAL_NOT_POSITIVE),
            (metric("holdout", profit_factor="1.29"), cert.GateReason.PROFIT_FACTOR_TOO_LOW),
            (metric("holdout", cost_stress_pass=False), cert.GateReason.COST_STRESS_FAILED),
            (metric("holdout", parameter_stability_pass=False), cert.GateReason.PARAMETERS_UNSTABLE),
        )
        for holdout, reason in cases:
            with self.subTest(reason=reason):
                result = cert.evaluate_strategy(evidence(holdout=holdout))
                self.assertEqual(result.outcome, cert.GateOutcome.REJECT)
                self.assertIn(reason, result.reasons)

    def test_small_effective_sample_is_insufficient_not_profitable(self):
        small = metric("small", trades=10)
        result = cert.evaluate_strategy(evidence(folds=(small,), holdout=small))
        self.assertEqual(result.outcome, cert.GateOutcome.INSUFFICIENT_EVIDENCE)
        self.assertIn(cert.GateReason.EFFECTIVE_SAMPLE_TOO_SMALL, result.reasons)

    def test_untouched_holdout_is_required_and_reuse_rejects(self):
        not_run = cert.evaluate_strategy(evidence(holdout=None, holdout_evaluations=0))
        self.assertEqual(not_run.outcome, cert.GateOutcome.INSUFFICIENT_EVIDENCE)
        self.assertEqual(not_run.reasons, (cert.GateReason.HOLDOUT_NOT_EVALUATED,
                                           cert.GateReason.EFFECTIVE_SAMPLE_TOO_SMALL))
        reused = cert.evaluate_strategy(evidence(holdout_evaluations=2))
        self.assertEqual(reused.outcome, cert.GateOutcome.REJECT)
        self.assertEqual(reused.reasons, (cert.GateReason.HOLDOUT_REUSED,))

    def test_negative_results_registry_and_multiple_testing_are_mandatory(self):
        missing = cert.evaluate_strategy(evidence(negative_results_recorded=False))
        self.assertEqual(missing.outcome, cert.GateOutcome.INSUFFICIENT_EVIDENCE)
        self.assertIn(cert.GateReason.NEGATIVE_RESULTS_MISSING, missing.reasons)
        alpha = cert.evaluate_strategy(evidence(adjusted_alpha="0.01"))
        self.assertEqual(alpha.outcome, cert.GateOutcome.REJECT)
        self.assertEqual(alpha.reasons, (cert.GateReason.MULTIPLE_TESTING_INVALID,))

    def test_invalid_provenance_and_metric_geometry_raise(self):
        with self.assertRaises(cert.CertificationError):
            cert.evaluate_strategy(evidence(data_hash="unknown"))
        with self.assertRaises(cert.CertificationError):
            cert.evaluate_strategy(evidence(holdout=metric(ci_lower_r="0.2", ci_upper_r="0.1")))

    def test_invalid_spec_and_mutable_folds_raise(self):
        invalid_spec = cert.DEFAULT_SPEC._replace(required_adjusted_alpha="0")
        with self.assertRaises(cert.CertificationError):
            cert.evaluate_strategy(evidence(), invalid_spec)
        with self.assertRaises(cert.CertificationError):
            cert.evaluate_strategy(evidence(folds=list(evidence().folds)))
        with self.assertRaises(cert.CertificationError):
            cert.evaluate_strategy(evidence(holdout_evaluations=True))

    def test_decision_is_deterministic(self):
        self.assertEqual(cert.evaluate_strategy(evidence()), cert.evaluate_strategy(evidence()))


if __name__ == "__main__":
    unittest.main()
