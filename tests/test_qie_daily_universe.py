import datetime as dt
import unittest
from types import SimpleNamespace as NS
from _load import load
import test_qie_replay_pipeline as fixture

pipeline = fixture.pipeline
cli = load("qie-research", "operator_cli")


class DailyReplayTests(unittest.TestCase):
    def setUp(self):
        base = fixture.ReplayPipelineTests()
        base.setUp()
        self.modules = base.modules
        for name in ("artifact_io", "ecb_fx", "policy", "universe", "daily_universe"):
            self.modules[name] = load("qie-research", name)
        self.modules["listing_history"] = NS(as_of=self.listing)
        self.modules["daily_spreads"] = NS(rebuild=lambda root, sessions, *_: {
            d: {"TEST": dict(distinct=4, quote_hash="b"*64, spread_bps="5")} for d in sessions})
        self.first = next(iter(base.sessions.values()))[0]
        self.days = [self.first + dt.timedelta(days=i) for i in range(-60, 2)]
        self.sessions = {at.date().isoformat(): (at, at + dt.timedelta(hours=1)) for at in self.days}
        self.doc = {"schema": "qie.daily-liquidity.v1", "sessions": {}}
        self.catalysts = []
        for i in (60, 61):
            at = self.days[i]
            day = at.date().isoformat()
            self.catalysts.append(pipeline.CatalystEvidence("TEST", day, "NONE", at, "e"*64))
            history = [dict(session=t.date().isoformat(), available_at=(t + dt.timedelta(hours=2)).isoformat(),
                            dollar_volume_usd="50000000", spread_bps="5", close_usd="10",
                            volume_hash="a"*64, quote_hash="b"*64) for t in self.days[i-60:i]]
            self.doc["sessions"][day] = {"TEST": dict(history=history, sector="TECH",
                observed_at=at.isoformat(), asset_id="A", leveraged_or_inverse=False)}
        self.rows = list(self.doc["sessions"].values())
        self.rows[1]["TEST"]["history"][-1]["close_usd"] = "151"
        fx = self.modules["ecb_fx"]
        prior = self.first - dt.timedelta(days=2)
        self.fx = fx.FxSnapshot(fx.ECB_HISTORY_URL, self.first, "f"*64, (
            fx.FxRate(fx.SCHEMA, "USD", "EUR", prior, self.first, "0.95", "e"*64),))
        bars = tuple(fixture.adapter.RawAlpacaBar(
            b.symbol, b.event_start + dt.timedelta(days=offset), b.open, b.high, b.low,
            b.close, b.volume, b.trade_count, b.vwap) for offset in (0, 1) for b in base.dataset.bars)
        end = self.first + dt.timedelta(days=2)
        page = fixture.adapter.ParsedBarsPage(fixture.adapter.ADAPTER_VERSION, "a"*64, end, "b"*64, bars, None)
        model = fixture.alpaca_dataset.AvailabilityModel("qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "c"*64)
        self.dataset = fixture.alpaca_dataset.build_dataset((page,), model, (), end)

    def listing(self, root, opened, artifacts):
        return dict(available_at=opened.isoformat(), records={"A": dict(symbol="TEST",
            exchange="NASDAQ", status="active", directory_match=True, tradable=True)},
            sources={"active": {"rows": [{"id": "A", "symbol": "TEST", "class": "us_equity",
                      "fractionable": False, "shortable": False}]}, "inactive": {"rows": []}})

    def screens(self):
        return self.modules["daily_universe"].build(self.doc, self.fx, self.dataset,
            self.sessions, "SPY", None, self.modules, cli._timestamp, None)

    def test_daily_exclusion_and_neighbors(self):
        screens = self.screens()
        args = (self.dataset, (), self.catalysts, "SPY", self.modules, self.sessions)
        result = pipeline.generate(*args, daily=screens)
        self.assertEqual(result, pipeline.generate(*args, daily=screens, reuse=False))
        self.assertEqual(len(result.base_series[0].outcomes), 1)
        self.assertEqual(len(result.executions), 18)
        excluded = [r for r in result.executions if r["session"] == "2026-12-01"]
        self.assertEqual(len(excluded), 9)
        self.assertTrue(all(r["reason"] == "UNIVERSE_EXCLUDED" and
                            r["exclusions"] == ("PRICE_MAX",) for r in excluded))
        screens.pop("2026-12-01")
        with self.assertRaises(pipeline.ReplayPipelineError):
            pipeline.generate(*args, daily=screens)

    def test_future_duplicate_or_missing_observations_rejected(self):
        rows = self.rows[0]["TEST"]["history"]
        for change in (dict(available_at=self.days[-1].isoformat()), dict(session=rows[0]["session"]),
                       dict(quote_hash=""), dict(spread_bps="NaN")):
            saved = rows[-1]
            rows[-1] = dict(saved, **change)
            with self.assertRaises(ValueError):
                self.screens()
            rows[-1] = saved
        rows.pop()
        with self.assertRaises(ValueError):
            self.screens()

    def test_daily_spread_is_recalculated_and_bound_to_hash(self):
        first, second = self.rows
        before = self.screens()
        for row in second["TEST"]["history"]:
            row["spread_bps"] = "21"
        with self.assertRaisesRegex(ValueError, "daily spread evidence mismatch"):
            self.screens()
        for row in second["TEST"]["history"]:
            row["spread_bps"] = "5"
        second["TEST"]["history"][-1]["quote_hash"] = "c"*64
        with self.assertRaisesRegex(ValueError, "daily spread evidence mismatch"):
            self.screens()
        second["TEST"]["history"][-1]["quote_hash"] = "b"*64
        second["TEST"]["history"][-1]["close_usd"] = "30"
        after = self.screens()
        self.assertEqual(before["2026-11-30"], after["2026-11-30"])
        self.assertEqual(after["2026-12-01"].symbols, ("TEST",))
        self.assertNotEqual(before["2026-12-01"].snapshot_hash, after["2026-12-01"].snapshot_hash)
