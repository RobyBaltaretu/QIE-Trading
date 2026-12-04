import datetime
import hashlib
import os
import tempfile
import unittest

from _load import load


registry = load("qie-paper", "readiness_registry")
UTC = datetime.timezone.utc


class ReadinessRegistryTests(unittest.TestCase):
    def test_artifacts_drive_flags_and_expiring_evidence_fails_closed(self):
        now = datetime.datetime(2026, 12, 2, 12, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temporary:
            artifact = os.path.join(temporary, "evidence.json")
            with open(artifact, "wb") as output:
                output.write(b"{}")
            digest = hashlib.sha256(b"{}").hexdigest()
            connection = registry.connect(os.path.join(temporary, "ready.sqlite3"))
            try:
                registry.record(connection, "DATASET", "CERTIFICATION_ELIGIBLE",
                                digest, artifact, now)
                registry.record(connection, "FX", "VERIFIED", digest, artifact,
                                now, expires_at=now + datetime.timedelta(seconds=30))
                registry.record(
                    connection, "STREAM", "HEALTHY", digest, artifact, now,
                    expires_at=now + datetime.timedelta(seconds=30),
                )
                flags = registry.external_flags(connection, True, True, now)
                self.assertTrue(flags["dataset_ready"])
                self.assertTrue(flags["fx_ready"])
                self.assertTrue(flags["stream_ready"])
                self.assertFalse(registry.external_flags(
                    connection, True, True,
                    now + datetime.timedelta(seconds=30))["fx_ready"])
                later = registry.external_flags(
                    connection, True, True, now + datetime.timedelta(seconds=31),
                )
                self.assertFalse(later["stream_ready"])
                self.assertFalse(later["fx_ready"])
                self.assertTrue(registry.verify(connection))
            finally:
                connection.close()

    def test_missing_or_changed_artifact_and_chain_tamper_are_rejected(self):
        now = datetime.datetime(2026, 12, 2, 12, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temporary:
            artifact = os.path.join(temporary, "evidence.json")
            with open(artifact, "wb") as output:
                output.write(b"one")
            digest = hashlib.sha256(b"one").hexdigest()
            connection = registry.connect(os.path.join(temporary, "ready.sqlite3"))
            registry.record(connection, "FX", "VERIFIED", digest, artifact, now)
            with open(artifact, "wb") as output:
                output.write(b"two")
            self.assertFalse(registry.latest(connection, now)["FX"]["valid"])
            connection.execute("UPDATE readiness_events SET status='PASS'")
            with self.assertRaises(registry.ReadinessRegistryError):
                registry.verify(connection)
            connection.close()


if __name__ == "__main__":
    unittest.main()
