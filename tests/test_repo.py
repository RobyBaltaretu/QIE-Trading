"""Repository contracts for the current QIE layout.

The legacy day-trader skill pack is not an installation contract for QIE.
Build artefacts are checked by CI, not by inspecting a developer's dist/.
"""

import json
import os
import unittest

from _load import ROOT, load


class Repo(unittest.TestCase):
    def test_qie_components_and_contracts_exist(self):
        for path in (
            "qie-research/policy.py",
            "qie-research/replay_pipeline.py",
            "qie-research/certification.py",
            "qie-paper/paper_orchestrator.py",
            "qie-paper/oms.py",
            "qie-paper/risk_ledger.py",
            "qie-paper/dashboard.py",
            "qie-frontend/src/main.tsx",
            "docs/contracts/backtest-v1.md",
            "docs/adr/0001-qie-architecture-and-scope.md",
        ):
            with self.subTest(path=path):
                self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)

    def test_frontend_has_reproducible_build_inputs(self):
        frontend = os.path.join(ROOT, "qie-frontend")
        with open(os.path.join(frontend, "package.json"), encoding="utf-8") as source:
            package = json.load(source)
        with open(os.path.join(frontend, "package-lock.json"), encoding="utf-8") as source:
            lockfile = json.load(source)
        self.assertEqual(package["name"], lockfile["name"])
        self.assertIn("build", package["scripts"])
        self.assertTrue(package.get("private"))
        self.assertTrue(os.path.isfile(os.path.join(frontend, "vite.config.ts")))
        self.assertTrue(os.path.isfile(os.path.join(frontend, "tsconfig.json")))

    def test_qie_stays_research_only_and_live_disabled(self):
        policy = load("qie-research", "policy").DEFAULT_POLICY
        self.assertEqual(policy.mode, "RESEARCH_ONLY")
        self.assertEqual(policy.provider.external_budget_eur_monthly, 0)
        self.assertFalse(policy.provider.allow_live_endpoint)
        self.assertFalse(policy.risk.allow_overnight)

    def test_dashboard_fallback_has_no_editorial_dash(self):
        with open(os.path.join(ROOT, "qie-paper", "dashboard.py"), encoding="utf-8") as source:
            self.assertNotIn("\u2014", source.read())

    def test_no_installable_legacy_broker_route(self):
        for path in (".claude-plugin", "trader-broker", "trader-budget",
                     "trader-risk/check.py", "trader-risk/SKILL.md"):
            with self.subTest(path=path):
                self.assertFalse(os.path.exists(os.path.join(ROOT, path)), path)
        for directory in (name for name in os.listdir(ROOT)
                          if name.startswith(("qie-", "trader-"))
                          and os.path.isdir(os.path.join(ROOT, name))):
            for name in os.listdir(os.path.join(ROOT, directory)):
                if not name.endswith((".py", ".md", ".json")):
                    continue
                with open(os.path.join(ROOT, directory, name), encoding="utf-8") as source:
                    text = source.read()
                with self.subTest(path=directory + "/" + name):
                    self.assertNotIn("place_stock_order", text)
                    self.assertNotIn("alpaca-mcp-server", text)


if __name__ == "__main__":
    unittest.main()
