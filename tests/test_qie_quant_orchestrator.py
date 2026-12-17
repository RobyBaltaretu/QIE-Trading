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
        "TEST_STRATEGY", "ALL", value, "%064x" % (index + 1),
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
