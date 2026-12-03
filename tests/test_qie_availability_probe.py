import datetime
import json
import os
import tempfile
import unittest

from _load import load


probe = load("qie-research", "availability_probe")
dataset = load("qie-research", "alpaca_dataset")
UTC = datetime.timezone.utc


def observation(session_offset, index, delay=2, symbol="SPY"):
    start = datetime.datetime(2026, 11, 2 + session_offset, 14, 30,
                              tzinfo=UTC) + datetime.timedelta(minutes=5 * index)
    end = start + datetime.timedelta(minutes=5)
    return probe.AvailabilityObservation(
        symbol, start, 300, end - datetime.timedelta(seconds=1),
        end + datetime.timedelta(seconds=delay - 1),
        end + datetime.timedelta(seconds=delay),
        ("%064x" % (index + 1)), ("%064x" % (index + 1001)),
        ("%064x" % (index + 2001)),
    )


class AvailabilityProbeTests(unittest.TestCase):
    def test_preregistered_sample_produces_hash_bound_verified_model(self):
        observations = tuple(
            observation(session, index + (session * 20))
            for session in range(5) for index in range(20)
        )
        evidence = probe.build_evidence(observations)
        self.assertEqual(evidence.status, "EMPIRICALLY_VERIFIED")
        self.assertEqual(evidence.model_delay_seconds, 7)
        self.assertTrue(probe.validate_evidence(evidence))
        model = probe.to_dataset_model(evidence, dataset)
        self.assertTrue(model.empirically_verified)
        self.assertEqual(model.evidence_hash, evidence.evidence_hash)

    def test_small_sample_is_explicitly_non_certifiable(self):
        evidence = probe.build_evidence((observation(0, 0),))
        self.assertEqual(evidence.status, "INSUFFICIENT_EVIDENCE")
        model = probe.to_dataset_model(evidence, dataset)
        self.assertFalse(model.empirically_verified)
        self.assertIsNone(model.evidence_hash)

    def test_first_present_upper_bound_is_valid_but_fabricated_absence_fails(self):
        item = observation(0, 0)._replace(last_absent_at=None,
                                          absent_response_hash=None)
        evidence = probe.build_evidence((item,))
        self.assertEqual(evidence.model_delay_seconds, 7)
        self.assertEqual(evidence.status, "INSUFFICIENT_EVIDENCE")
        with self.assertRaises(probe.AvailabilityProbeError):
            probe.build_evidence((item._replace(absent_response_hash="1" * 64),))

    def test_aggregate_count_does_not_certify_an_under_sampled_symbol(self):
        observations = tuple(
            observation(session, index + (session * 20))
            for session in range(5) for index in range(20)
        )
        observations += (observation(0, 100, symbol="AAPL"),)
        evidence = probe.build_evidence(observations)
        self.assertEqual(evidence.observation_count, 101)
        self.assertEqual(evidence.symbol_count, 2)
        self.assertEqual(evidence.status, "INSUFFICIENT_EVIDENCE")

    def test_duplicate_unbounded_poll_and_tampering_fail(self):
        item = observation(0, 0)
        with self.assertRaises(probe.AvailabilityProbeError):
            probe.build_evidence((item, item))
        with self.assertRaises(probe.AvailabilityProbeError):
            probe.build_evidence((item._replace(
                first_present_at=item.last_absent_at + datetime.timedelta(seconds=11),
            ),))
        evidence = probe.build_evidence((item,))
        with self.assertRaises(probe.AvailabilityProbeError):
            probe.validate_evidence(evidence._replace(model_delay_seconds=1))

    def test_evidence_file_round_trip_and_tamper_detection(self):
        evidence = probe.build_evidence((observation(0, 0),))
        with tempfile.TemporaryDirectory() as temporary:
            path = probe.persist(temporary, evidence)
            self.assertEqual(probe.load(path), evidence)
            with open(path, encoding="utf-8") as source:
                payload = json.load(source)
            payload["model_delay_seconds"] = 1
            with open(path, "w", encoding="utf-8") as output:
                json.dump(payload, output)
            with self.assertRaises(probe.AvailabilityProbeError):
                probe.load(path)


if __name__ == "__main__":
    unittest.main()
