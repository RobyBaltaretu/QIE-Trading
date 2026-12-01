import datetime
import unittest
from decimal import Decimal

from _load import load


validation = load("qie-research", "validation")
UTC = datetime.timezone.utc
CREATED = datetime.datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
SESSIONS = tuple(
    datetime.date(2020, 1, 1) + datetime.timedelta(days=index)
    for index in range(800)
)


class WalkForwardProtocol(unittest.TestCase):
    def test_default_plan_is_deterministic_disjoint_and_holdout_sealed(self):
        first = validation.build_walk_forward_plan(SESSIONS, validation.DEFAULT_SPEC, CREATED)
        second = validation.build_walk_forward_plan(SESSIONS, validation.DEFAULT_SPEC, CREATED)
        self.assertEqual(first, second)
        self.assertTrue(validation.validate_walk_forward_plan(first, SESSIONS))
        self.assertEqual(len(first.holdout), 126)
        holdout = set(first.holdout)
        for fold in first.folds:
            groups = (fold.train, fold.purge, fold.validation, fold.embargo, fold.test)
            self.assertFalse(holdout.intersection(set().union(*groups)))
            combined = sum((len(group) for group in groups), 0)
            self.assertEqual(combined, len(set().union(*groups)))

    def test_bonferroni_alpha_is_predeclared(self):
        plan = validation.build_walk_forward_plan(SESSIONS, validation.DEFAULT_SPEC, CREATED)
        self.assertEqual(Decimal(plan.adjusted_alpha), Decimal("0.0025"))

    def test_purge_and_embargo_are_between_fit_and_test_windows(self):
        plan = validation.build_walk_forward_plan(SESSIONS, validation.DEFAULT_SPEC, CREATED)
        first = plan.folds[0]
        self.assertLess(max(first.train), min(first.purge))
        self.assertLess(max(first.purge), min(first.validation))
        self.assertLess(max(first.validation), min(first.embargo))
        self.assertLess(max(first.embargo), min(first.test))

    def test_rolling_train_is_fixed_when_expanding_is_false(self):
        spec = validation.DEFAULT_SPEC._replace(expanding_train=False)
        plan = validation.build_walk_forward_plan(SESSIONS, spec, CREATED)
        self.assertGreater(len(plan.folds), 1)
        self.assertTrue(all(len(fold.train) == spec.train_sessions for fold in plan.folds))
        self.assertGreater(plan.folds[1].train[0], plan.folds[0].train[0])

    def test_duplicate_reordered_and_insufficient_sessions_are_rejected(self):
        with self.assertRaises(validation.ValidationProtocolError):
            validation.build_walk_forward_plan(SESSIONS + (SESSIONS[-1],), validation.DEFAULT_SPEC, CREATED)
        with self.assertRaises(validation.ValidationProtocolError):
            validation.build_walk_forward_plan(tuple(reversed(SESSIONS)), validation.DEFAULT_SPEC, CREATED)
        with self.assertRaises(validation.ValidationProtocolError):
            validation.build_walk_forward_plan(SESSIONS[:400], validation.DEFAULT_SPEC, CREATED)

    def test_invalid_alpha_and_hypothesis_count_are_rejected(self):
        for spec in (
            validation.DEFAULT_SPEC._replace(familywise_alpha="1"),
            validation.DEFAULT_SPEC._replace(familywise_alpha="nan"),
            validation.DEFAULT_SPEC._replace(max_hypotheses=0),
        ):
            with self.subTest(spec=spec):
                with self.assertRaises(validation.ValidationProtocolError):
                    validation.build_walk_forward_plan(SESSIONS, spec, CREATED)

    def test_mutated_plan_fails_validation(self):
        plan = validation.build_walk_forward_plan(SESSIONS, validation.DEFAULT_SPEC, CREATED)
        mutated = plan._replace(holdout=plan.holdout[:-1])
        with self.assertRaises(validation.ValidationProtocolError):
            validation.validate_walk_forward_plan(mutated, SESSIONS)


if __name__ == "__main__":
    unittest.main()
