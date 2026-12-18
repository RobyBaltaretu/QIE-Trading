import datetime
import os
import tempfile
import unittest

from _load import load


orchestrator = load("qie-research", "quant_orchestrator")
metrics = load("qie-research", "quant_metrics")
bootstrap = load("qie-research", "bootstrap")
certification = load("qie-research", "certification")
validation = load("qie-research", "validation")
registry = load("qie-research", "experiment_registry")
UTC = datetime.timezone.utc


def build_series(sessions, value):
    outcomes = tuple(bootstrap.TradeOutcome(
        day.isoformat(), datetime.datetime.combine(day, datetime.time(21), UTC),
        "TEST_STRATEGY", "ALL", value, "%064x" % (index + 1), "0.04",
    ) for index, day in enumerate(sessions))
    variants = tuple(metrics.VariantSeries(
        "neighbor-%d" % neighbor, "%064x" % (900 + neighbor),
        tuple(item._replace(net_r=str(float(value) - neighbor * 0.001))
              for item in outcomes),
    ) for neighbor in (1, 2))
    return metrics.EvaluationSeries("TEST_STRATEGY", "ALL", outcomes, variants)


class QuantOrchestratorTests(unittest.TestCase):
    def setUp(self):
        first = datetime.date(2024, 1, 1)
        self.sessions = tuple(first + datetime.timedelta(days=index)
                              for index in range(703))
        self.now = datetime.datetime(2026, 12, 2, tzinfo=UTC)
        self.modules = {
            "validation": validation, "experiment_registry": registry,
            "quant_metrics": metrics, "bootstrap": bootstrap,
            "certification": certification,
        }

    def spec(self, experiment_id):
        return orchestrator.QuantRunSpec(
            experiment_id, "TEST_STRATEGY", "1.0.0", 1, self.sessions,
            "a" * 64, "b" * 64, "c" * 64,
        )

    def test_positive_development_cannot_consume_holdout_or_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            connection = registry.connect(os.path.join(temporary, "experiments.sqlite3"))
            result = orchestrator.run(
                self.spec("positive"), build_series(self.sessions, "0.20"),
                connection, self.now, self.modules,
            )
            self.assertFalse(result.holdout_evaluated)
            self.assertTrue(result.evidence.negative_results_recorded)
            self.assertEqual(result.decision.outcome,
                             certification.GateOutcome.INSUFFICIENT_EVIDENCE)
            self.assertEqual(registry.read_state(
                connection, "positive",
            ).final_outcome, registry.FinalOutcome.INSUFFICIENT_EVIDENCE)
            connection.close()

    def test_cost_stress_can_fail_despite_positive_interval(self):
        calendar = self.sessions[:80]
        series = build_series(calendar, "0.01")
        metric, report = metrics.aggregate_development(
            series, calendar, self.now, "0.0025", bootstrap, certification)
        self.assertGreater(float(metric.ci_lower_r), 0)
        self.assertFalse(metric.cost_stress_pass)
        self.assertAlmostEqual(float(report["stress_mean"]), -0.01)
        self.assertEqual(float(report["stress_pf"]), 0)
        self.assertAlmostEqual(float(report["stress_dd"]), 0.8)

    def test_noninformative_neighbors_and_missing_costs(self):
        calendar = self.sessions[:80]
        series = build_series(calendar, "0.20")
        clones = tuple(v._replace(outcomes=series.outcomes) for v in series.neighboring_variants)
        metric, _ = metrics.aggregate_development(
            series._replace(neighboring_variants=clones), calendar, self.now, "0.0025",
            bootstrap, certification)
        self.assertFalse(metric.parameter_stability_pass)
        invalid = series._replace(outcomes=tuple(o._replace(realized_cost_r=None) for o in series.outcomes))
        with self.assertRaises(metrics.QuantMetricsError):
            metrics.aggregate_development(invalid, calendar, self.now, "0.0025", bootstrap, certification)

    def test_640_sessions_produce_189_oos_observations(self):
        calendar = self.sessions[:640]
        conn = registry.connect(":memory:")
        self.addCleanup(conn.close)
        result = orchestrator.run(self.spec("short")._replace(sessions=calendar),
                                  build_series(calendar, "0.20"), conn, self.now, self.modules)
        self.assertEqual(result.aggregate["sessions"], 189)
        self.assertEqual(result.aggregate["interval"]["alpha"], "0.0025")
        self.assertEqual(len(result.evidence.folds), 1)
        self.assertEqual(len(registry.read_state(conn, "short").folds), 3)
        self.assertIn(certification.GateReason.EFFECTIVE_SAMPLE_TOO_SMALL, result.decision.reasons)
        self.assertFalse(result.holdout_evaluated)

    def test_negative_development_never_consumes_holdout(self):
        with tempfile.TemporaryDirectory() as temporary:
            connection = registry.connect(os.path.join(temporary, "experiments.sqlite3"))
            result = orchestrator.run(
                self.spec("negative"), build_series(self.sessions, "-0.10"),
                connection, self.now, self.modules,
            )
            self.assertFalse(result.holdout_evaluated)
            self.assertEqual(result.decision.outcome,
                             certification.GateOutcome.REJECT)
            self.assertIsNone(registry.read_state(
                connection, "negative",
            ).holdout_metrics_hash)
            connection.close()


if __name__ == "__main__":
    unittest.main()
