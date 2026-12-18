import datetime
import unittest

from _load import load


bootstrap = load("qie-research", "bootstrap")
UTC = datetime.timezone.utc
AS_OF = datetime.datetime(2026, 12, 1, tzinfo=UTC)


def outcomes(count=40, net="0.20", regime="UPWARD_TREND", offset=0):
    start = datetime.datetime(2026, 1, 1, tzinfo=UTC)
    return tuple(bootstrap.TradeOutcome(
        "session-%03d" % (index + offset),
        start + datetime.timedelta(days=index + offset),
        "ORB_LONG_V1", regime, net, "%064x" % (index + offset + 1),
    ) for index in range(count))


class BootstrapTests(unittest.TestCase):
    def test_block_bootstrap_is_deterministic_hash_bound_and_cost_stressed(self):
        result = bootstrap.block_bootstrap(
            outcomes(), "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
        )
        self.assertEqual(result, bootstrap.block_bootstrap(
            outcomes(), "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
        ))
        self.assertEqual(result.observed_mean_net_r, "0.200000")
        self.assertEqual(result.stressed_mean_net_r, "0.150000")
        self.assertTrue(bootstrap.validate_bootstrap_result(result))

    def test_corrected_tail_and_empty_sessions(self):
        from decimal import Decimal
        days = tuple(datetime.date(2026, 1, 1) + datetime.timedelta(days=i) for i in range(80))
        cases = tuple(o._replace(session_id=days[i*2].isoformat(), net_r=str(i % 7 - 2))
                      for i, o in enumerate(outcomes()))
        strict = bootstrap.session_interval(cases, days, AS_OF, Decimal("0.0025"))
        loose = bootstrap.session_interval(cases, days, AS_OF, Decimal("0.025"))
        self.assertLess(float(strict["lower"]), float(loose["lower"]))
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.session_interval(cases, days[:-2], AS_OF, Decimal("0.0025"))

    def test_similar_cases_filter_is_explicit(self):
        mixed = outcomes() + outcomes(10, net="-1", regime="SIDEWAYS", offset=40)
        result = bootstrap.block_bootstrap(
            mixed, "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
        )
        self.assertEqual(result.case_count, 40)

    def test_insufficient_cases_future_reordered_and_duplicates_fail(self):
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.block_bootstrap(
                outcomes(29), "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
            )
        future = list(outcomes())
        future[-1] = future[-1]._replace(available_at=AS_OF + datetime.timedelta(days=1))
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.block_bootstrap(future, "ORB_LONG_V1", "UPWARD_TREND", AS_OF)
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.block_bootstrap(tuple(reversed(outcomes())), "ORB_LONG_V1", "UPWARD_TREND", AS_OF)
        duplicate = list(outcomes())
        duplicate[-1] = duplicate[-1]._replace(session_id=duplicate[0].session_id)
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.block_bootstrap(duplicate, "ORB_LONG_V1", "UPWARD_TREND", AS_OF)

    def test_negative_synthetic_series_does_not_create_positive_interval(self):
        result = bootstrap.block_bootstrap(
            outcomes(net="-0.10"), "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
        )
        self.assertLess(float(result.ci_upper_net_r), 0)
        self.assertEqual(result.probability_mean_positive, "0.000000")

    def test_tamper_and_invalid_spec_are_rejected(self):
        result = bootstrap.block_bootstrap(
            outcomes(), "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
        )
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.validate_bootstrap_result(result._replace(case_count=41))
        with self.assertRaises(bootstrap.BootstrapError):
            bootstrap.block_bootstrap(
                outcomes(), "ORB_LONG_V1", "UPWARD_TREND", AS_OF,
                bootstrap.DEFAULT_SPEC._replace(block_length=1),
            )


if __name__ == "__main__":
    unittest.main()
