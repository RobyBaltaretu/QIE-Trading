import datetime
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

from _load import load

cli = load("qie-research", "operator_cli")
artifacts = load("qie-research", "artifact_io")


class BatchProvenanceTests(unittest.TestCase):
    def test_renamed_fabrication_rejected_and_series_regenerated(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "inputs.json"
            data.write_text("[]", encoding="utf8")
            at = datetime.datetime(2025, 1, 2, 15, tzinfo=datetime.timezone.utc)
            clock = load("qie-research", "market_clock")
            record = clock.SessionRecord("XNYS", "2025-01-02", at - datetime.timedelta(minutes=30),
                                         at + datetime.timedelta(hours=6), False)
            calendar = artifacts.persist(root, "calendar", clock.build_calendar_snapshot(
                "test", at, "fixture", "1", "f"*64, (record,)))
            fx = load("qie-research", "ecb_fx")
            pinned = artifacts.persist(root, "fx", fx.FxSnapshot(fx.ECB_HISTORY_URL, at, "a"*64, ()))
            args = NS(dataset_dir=root, universe_evidence=pinned["path"], catalyst_evidence=data,
                      runtime_root=root, fx_evidence=pinned["path"], evidence_root=root,
                      benchmark="SPY", calendar_evidence=calendar["path"])
            dataset = NS(dataset_id="synthetic", symbols=("SPY", "AAPL"), bars=[NS(event_start=at)])
            trade = NS(session_id="test", available_at=at, net_r="-0.5", realized_cost_r="0.03", evidence_hash="a"*64)
            series = NS(strategy_id="TEST", regime="TEST", outcomes=(trade,),
                        neighboring_variants=())
            pipeline = Mock(return_value=NS(base_series=(series,), run_hash="b"*64,
                                           executions=(), execution_metrics=(), no_trade_counts=(), skipped_session_groups=()))
            modules = dict(code_provenance=NS(snapshot=lambda root: NS(code_hash="c"*64)),
                           dataset_store=NS(verify_bundle=lambda path: {"manifest_hash": "d"*64},
                                            load_bundle=lambda *args: dataset),
                           alpaca_adapter=None, alpaca_dataset=None, artifact_io=artifacts,
                           daily_universe=NS(build=lambda *args: {}), ecb_fx=fx,
                           market_clock=clock, quote_store=load("qie-paper", "quote_store"), replay_pipeline=NS(generate=pipeline))
            doc, _, _ = cli._regenerate(args, modules)
            original = artifacts.persist(root, "batch", doc)
            _, regenerated, _ = cli._verified_replay(args, modules, original["content_hash"])
            self.assertIs(regenerated[0], series)
            doc["experiments"][0]["outcomes"][0]["net_r"] = "900"
            forged = artifacts.persist(root, "batch", doc)
            _, valid_new_hash = artifacts.load(forged["path"])
            with self.assertRaisesRegex(ValueError, "differs"):
                cli._verified_replay(args, modules, valid_new_hash)
            self.assertEqual(pipeline.call_count, 3)
