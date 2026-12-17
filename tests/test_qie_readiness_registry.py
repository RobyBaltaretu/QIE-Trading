import datetime
import hashlib
import os
import tempfile
import unittest

from _load import load


registry = load("qie-paper", "readiness_registry")
UTC = datetime.timezone.utc


def _writer(path, worker, barrier):
    conn = registry.connect(path)
    try:
        barrier.wait(timeout=30)
        for i in range(50):
            registry.record(conn, "FX", "VERIFIED", "%064x" % (worker*100 + i),
                            path, datetime.datetime.now(UTC))
    finally:
        conn.close()


class ReadinessRegistryTests(unittest.TestCase):
    def test_concurrent_writers_extend_exactly_one_chain(self):
        import concurrent.futures
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as tmp, ctx.Manager() as manager, \
                concurrent.futures.ProcessPoolExecutor(4, mp_context=ctx) as pool:
            barrier = manager.Barrier(4)
            for trial in range(20):
                path = os.path.join(tmp, "ready-%d.sqlite3" % trial)
                db = registry.connect(path)
                try:
                    jobs = [pool.submit(_writer, path, i, barrier) for i in range(4)]
                    for job in jobs:
                        job.result(timeout=60)
                    self.assertEqual(db.execute("SELECT COUNT(*), COUNT(DISTINCT previous_hash) "
                                                "FROM readiness_events").fetchone(), (200, 200))
                    self.assertTrue(registry.verify(db))
                finally:
                    db.close()

    def test_read_uses_verified_rows_and_does_not_extend_corrupt_history(self):
        db = registry.connect(":memory:")
        self.addCleanup(db.close)
        now = datetime.datetime.now(UTC)
        args = (db, "FX", "VERIFIED", "a" * 64, "irrelevant", now)
        registry.record(*args)
        queries = []
        db.set_trace_callback(queries.append)
        registry.latest(db, now)
        self.assertEqual(len([s for s in queries if "FROM readiness_events" in s]), 1)
        db.execute("UPDATE readiness_events SET status='PASS'")
        db.commit()
        with self.assertRaises(registry.ReadinessRegistryError):
            registry.record(*args)
        self.assertFalse(db.in_transaction)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM readiness_events").fetchone()[0], 1)

    def test_generic_digest_cannot_certify_even_for_existing_records(self):
        from unittest.mock import patch
        now = datetime.datetime(2026, 12, 2, 12, tzinfo=UTC)
        db = registry.connect(":memory:")
        self.addCleanup(db.close)
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "unverified.json")
            with open(path, "wb") as target:
                target.write(b"{}")
            args = (db, "QUANT_GATE", "PASS", hashlib.sha256(b"{}").hexdigest(), path, now)
            with self.assertRaises(registry.ReadinessRegistryError):
                registry.record(*args)
            # Reproduce a legacy row with a valid event chain and matching file.
            with patch.dict(registry.ALLOWED, {"QUANT_GATE": {"PASS"}}):
                registry.record(*args)
            self.assertTrue(registry.verify(db))
            legacy = registry.latest(db, now)["QUANT_GATE"]
            self.assertEqual(legacy["status"], "PASS")
            self.assertFalse(legacy["valid"])
            self.assertFalse(registry.external_flags(db, True, False, now)["strategy_certified"])
            registry.record(db, "QUANT_GATE", "INSUFFICIENT_EVIDENCE", args[3], path, now)
            self.assertTrue(registry.latest(db, now)["QUANT_GATE"]["valid"])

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
