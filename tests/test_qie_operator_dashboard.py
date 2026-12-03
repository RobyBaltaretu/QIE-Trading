import datetime
import hashlib
import os
import tempfile
import unittest
from types import SimpleNamespace

from _load import load


operator = load("qie-paper", "operator_cli")
registry = load("qie-paper", "readiness_registry")
runtime = load("qie-paper", "runtime")
stream_health = load("qie-paper", "stream_health")
NOW = datetime.datetime(2026, 12, 3, 14, tzinfo=datetime.timezone.utc)


class MissingSecrets:
    @staticmethod
    def load(path, credentials_type):
        raise FileNotFoundError(path)


MODULES = {
    "runtime": runtime,
    "readiness_registry": registry,
    "stream_health": stream_health,
    "secret_store": MissingSecrets,
    "config": SimpleNamespace(Credentials=object),
}


class OperatorDashboardTests(unittest.TestCase):
    def test_missing_registry_fails_closed_without_creating_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = os.path.join(temporary, "not-created")
            flags = operator._flags("missing-secret", root, MODULES, NOW)
            self.assertFalse(flags["dataset_ready"])
            self.assertFalse(flags["credentials_ready"])
            self.assertFalse(flags["stream_ready"])
            self.assertFalse(os.path.exists(root))
            self.assertEqual(operator._dashboard_evidence(root, MODULES)["items"], [])

    def test_readiness_gets_committed_snapshot_during_writer_transaction(self):
        with tempfile.TemporaryDirectory() as temporary:
            artifact = os.path.join(temporary, "evidence.json")
            with open(artifact, "wb") as output:
                output.write(b"{}")
            writer = registry.connect(os.path.join(temporary, "readiness.sqlite3"))
            try:
                registry.record(writer, "DATASET", "CERTIFICATION_ELIGIBLE",
                                hashlib.sha256(b"{}").hexdigest(), artifact, NOW)
                writer.execute("BEGIN IMMEDIATE")
                try:
                    flags = operator._flags("missing-secret", temporary, MODULES, NOW)
                    evidence = operator._dashboard_evidence(temporary, MODULES)
                    self.assertTrue(flags["dataset_ready"])
                    self.assertEqual(evidence["items"][0]["kind"], "DATASET")
                finally:
                    writer.rollback()
            finally:
                writer.close()

    def test_existing_stream_uses_its_own_snapshot(self):
        with tempfile.TemporaryDirectory() as temporary:
            connection = stream_health.connect(
                os.path.join(temporary, "stream-health.sqlite3"))
            connection.close()
            flags = operator._flags("missing-secret", temporary, MODULES, NOW)
            self.assertFalse(flags["stream_ready"])


if __name__ == "__main__":
    unittest.main()
