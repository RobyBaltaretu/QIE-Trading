import unittest

from _load import load


readiness = load("qie-paper", "readiness")


class ReadinessTests(unittest.TestCase):
    def test_component_snapshot_names_every_blocker(self):
        components = []
        for name in readiness.REQUIRED_COMPONENTS:
            status = (readiness.ComponentStatus.BLOCKED if name in {"credentials", "strategy_certification"}
                      else readiness.ComponentStatus.READY)
            components.append(readiness.ComponentState(name, status, "test"))
        result = readiness.build_snapshot(components)
        self.assertEqual(result.overall, readiness.ComponentStatus.BLOCKED)
        self.assertEqual(result.blockers, ("credentials", "strategy_certification"))

    def test_all_ready_and_incomplete_component_set(self):
        components = tuple(readiness.ComponentState(
            name, readiness.ComponentStatus.READY, "verified",
        ) for name in readiness.REQUIRED_COMPONENTS)
        self.assertEqual(readiness.build_snapshot(components).overall,
                         readiness.ComponentStatus.READY)
        with self.assertRaises(ValueError):
            readiness.build_snapshot(components[:-1])


if __name__ == "__main__":
    unittest.main()
