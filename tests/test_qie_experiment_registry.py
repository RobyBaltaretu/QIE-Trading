import datetime
import os
import sqlite3
import tempfile
import unittest

from _load import load


registry = load("qie-research", "experiment_registry")
NOW = datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.timezone.utc)


def spec(experiment_id="exp-1", hypothesis_index=1):
    return registry.ExperimentSpec(
        registry.REGISTRY_SCHEMA, experiment_id, "ORB", "1.0.0",
        hypothesis_index, "0.0025", "a" * 64, "b" * 64,
        "c" * 64, "d" * 64,
    )


class ExperimentRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "experiments.sqlite3")
        self.connection = registry.connect(self.path)

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def register(self):
        registry.register_experiment(self.connection, spec(), NOW)

    def test_registration_and_event_chain_are_deterministic(self):
        self.register()
        state = registry.read_state(self.connection, "exp-1")
        self.assertEqual(state.event_count, 1)
        self.assertEqual(state.spec.strategy_id, "ORB")
        self.assertEqual(registry.verify_chain(self.connection, "exp-1"), (state.head_hash, 1))

    def test_duplicate_experiment_and_hypothesis_are_rejected(self):
        self.register()
        with self.assertRaises(registry.RegistryError):
            registry.register_experiment(self.connection, spec(), NOW)
        with self.assertRaises(registry.RegistryError):
            registry.register_experiment(self.connection, spec("exp-2"), NOW)

    def test_holdout_requires_folds_and_is_one_time_only(self):
        self.register()
        with self.assertRaises(registry.RegistryError):
            registry.evaluate_holdout(self.connection, "exp-1", "e" * 64, NOW)
        registry.record_fold(self.connection, "exp-1", "fold-1", "f" * 64, NOW)
        registry.evaluate_holdout(self.connection, "exp-1", "e" * 64, NOW)
        with self.assertRaises(registry.RegistryError):
            registry.evaluate_holdout(self.connection, "exp-1", "1" * 64, NOW)

    def test_pass_requires_holdout_but_rejection_is_always_recordable(self):
        self.register()
        registry.record_fold(self.connection, "exp-1", "fold-1", "f" * 64, NOW)
        with self.assertRaises(registry.RegistryError):
            registry.finalize_experiment(
                self.connection, "exp-1", "QUANT_GATE_PASS", "e" * 64, NOW,
            )
        registry.finalize_experiment(self.connection, "exp-1", "REJECT", "e" * 64, NOW)
        state = registry.read_state(self.connection, "exp-1")
        self.assertEqual(state.final_outcome, registry.FinalOutcome.REJECT)
        with self.assertRaises(registry.RegistryError):
            registry.record_fold(self.connection, "exp-1", "fold-2", "1" * 64, NOW)

    def test_complete_pass_path_is_audit_bound(self):
        self.register()
        registry.record_fold(self.connection, "exp-1", "fold-1", "f" * 64, NOW)
        registry.evaluate_holdout(self.connection, "exp-1", "e" * 64, NOW)
        registry.finalize_experiment(
            self.connection, "exp-1", "QUANT_GATE_PASS", "1" * 64, NOW,
        )
        state = registry.read_state(self.connection, "exp-1")
        self.assertEqual(state.event_count, 4)
        self.assertEqual(state.holdout_metrics_hash, "e" * 64)
        self.assertEqual(state.final_outcome, registry.FinalOutcome.QUANT_GATE_PASS)

    def test_chain_tamper_is_detected(self):
        self.register()
        self.connection.execute(
            "UPDATE experiment_events SET payload_json = ? WHERE sequence = 1",
            ('{"tampered":true}',),
        )
        with self.assertRaises(registry.RegistryError):
            registry.read_state(self.connection, "exp-1")

    def test_invalid_alpha_hash_and_naive_time_fail_closed(self):
        with self.assertRaises(registry.RegistryError):
            registry.register_experiment(
                self.connection, spec()._replace(adjusted_alpha="0.01"), NOW,
            )
        with self.assertRaises(registry.RegistryError):
            registry.register_experiment(
                self.connection, spec()._replace(data_hash="unknown"), NOW,
            )
        with self.assertRaises(registry.RegistryError):
            registry.register_experiment(
                self.connection, spec(), datetime.datetime(2026, 12, 1),
            )

    def test_wal_mode_is_enabled(self):
        mode = self.connection.execute("PRAGMA journal_mode").fetchone()[0]
        self.assertEqual(mode.lower(), "wal")


if __name__ == "__main__":
    unittest.main()
