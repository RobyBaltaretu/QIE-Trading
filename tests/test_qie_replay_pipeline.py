import datetime
import unittest

from _load import load


pipeline = load("qie-research", "replay_pipeline")
alpaca_dataset = load("qie-research", "alpaca_dataset")
adapter = load("qie-research", "alpaca_adapter")
features = load("qie-research", "features")
point = load("qie-research", "point_in_time")
regime = load("qie-research", "regime")
strategies = load("qie-research", "strategies")
backtest = load("qie-research", "backtest")
bootstrap = load("qie-research", "bootstrap")
quant_metrics = load("qie-research", "quant_metrics")
UTC = datetime.timezone.utc


def raw(symbol, start, index, close):
    opened = start + datetime.timedelta(minutes=5 * index)
    if symbol == "TEST" and index == 0:
        high, low, opened_price = "10.001", "9.20", close
    elif symbol == "TEST" and index == 3:
        high, low, opened_price = "10.013", "10.001", "10.002"
    elif symbol == "TEST" and index == 5:
        high, low, opened_price = "10.040", "10.010", "10.012"
    else:
        value = float(close)
        high, low, opened_price = str(value + 0.001), str(value - 0.001), close
    return adapter.RawAlpacaBar(
        symbol, opened, opened_price, high, low, close, "10000", 100, close,
    )


class ReplayPipelineTests(unittest.TestCase):
    def setUp(self):
        start = datetime.datetime(2026, 11, 30, 14, 30, tzinfo=UTC)
        self.sessions = {"2026-11-30": (start, start + datetime.timedelta(minutes=60))}
        test_closes = ("10.000", "10.001", "10.002", "10.012",
                       "10.012", "10.030", "10.031", "10.032",
                       "10.033", "10.034", "10.035", "10.036")
        spy_closes = tuple(str(100 + index * 0.001) for index in range(12))
        rows = tuple(raw("SPY", start, index, close)
                     for index, close in enumerate(spy_closes)) + tuple(
            raw("TEST", start, index, close)
            for index, close in enumerate(test_closes)
        )
        page = adapter.ParsedBarsPage(
            adapter.ADAPTER_VERSION, "a" * 64,
            datetime.datetime(2026, 11, 30, 22, tzinfo=UTC),
            "b" * 64, rows, None,
        )
        model = alpaca_dataset.AvailabilityModel(
            "qie.bar-end-delay.v1", 1,
            "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", True, "c" * 64,
        )
        self.dataset = alpaca_dataset.build_dataset(
            (page,), model, (), datetime.datetime(2026, 12, 1, tzinfo=UTC),
        )
        self.modules = {
            "alpaca_dataset": alpaca_dataset, "features": features,
            "point_in_time": point, "regime": regime,
            "strategies": strategies, "backtest": backtest,
            "bootstrap": bootstrap, "quant_metrics": quant_metrics,
        }

    def test_full_pipeline_generates_orb_outcome_and_neighbor_variants(self):
        result = pipeline.generate(
            self.dataset,
            (pipeline.UniverseMetric("TEST", "50000000", "5", "d" * 64,
                                     self.sessions["2026-11-30"][0]),),
            (pipeline.CatalystEvidence(
                "TEST", "2026-11-30", "NONE", self.sessions["2026-11-30"][0], "e" * 64,
            ),), "SPY", self.modules, self.sessions,
        )
        by_strategy = {item.strategy_id: item for item in result.base_series}
        self.assertEqual(len(by_strategy["ORB_LONG_V1"].outcomes), 1)
        self.assertEqual(len(by_strategy["ORB_LONG_V1"].neighboring_variants), 2)
        self.assertEqual(by_strategy["ORB_LONG_V1"].outcomes[0].session_id,
                         "2026-11-30")
        self.assertEqual(len(result.run_hash), 64)
        self.assertEqual(len(result.executions), 9)
        for row in result.execution_metrics:
            self.assertEqual(row["evaluated"], row["fills"] + row["no_trade"] + row["no_fill"])
        self.assertEqual(result.execution_metrics[0]["fill_rate"], "1")

    def test_optimized_and_reference_full_output_match_with_fill_and_neighbors(self):
        from unittest.mock import patch
        day = "2026-11-30"
        opened = self.sessions[day][0]
        args = (self.dataset, (pipeline.UniverseMetric("TEST", "50000000", "5", "d"*64, opened),),
                (pipeline.CatalystEvidence("TEST", day, "NONE", opened, "e"*64),),
                "SPY", self.modules, self.sessions)
        reference = pipeline.generate(*args, reuse=False)
        with patch.object(alpaca_dataset, "validate_dataset", wraps=alpaca_dataset.validate_dataset) as check:
            optimized = pipeline.generate(*args)
            check.assert_called_once_with(self.dataset)
        self.assertEqual(optimized, reference)
        self.assertEqual(optimized.execution_metrics[0]["fills"], 1)
        self.assertEqual(len(optimized.executions), 9)

    def test_core_window_and_opening_window_are_isolated(self):
        import random
        rng = random.Random(123)
        day = "2026-11-30"
        start = self.sessions[day][0]
        rows = []
        for symbol in ("SPY", "TEST"):
            price = 30
            for i in range(36):
                o = price
                price += rng.uniform(-0.15, 0.15)
                rows.append(adapter.RawAlpacaBar(
                    symbol, start + datetime.timedelta(minutes=i*5), str(o),
                    str(max(price, o)+0.05), str(min(price, o)-0.05), str(price),
                    str(rng.randint(10000, 30000)), 100, str(price)))
        at = self.dataset.created_at
        page = adapter.ParsedBarsPage(adapter.ADAPTER_VERSION, "a"*64, at, "b"*64, tuple(rows), None)
        frozen = alpaca_dataset.build_dataset((page,), self.dataset.availability_model, (), at)
        args = (frozen, (pipeline.UniverseMetric("TEST", "50000000", "5", "d"*64, start),),
                (pipeline.CatalystEvidence("TEST", day, "NONE", start, "e"*64),),
                "SPY", self.modules, {day: (start, start + datetime.timedelta(hours=3))})
        self.assertEqual(pipeline.generate(*args), pipeline.generate(*args, reuse=False))

    def test_runaway_is_recorded_but_never_counted_as_a_fill(self):
        from unittest.mock import patch
        original = strategies.orb_long

        def runaway(context, spec):
            signal = original(context, spec)
            if signal.status.value == "CANDIDATE":
                return signal._replace(entry_price="9.99")
            return signal

        with patch.object(strategies, "orb_long", runaway):
            result = pipeline.generate(
                self.dataset, (pipeline.UniverseMetric("TEST", "50000000", "5", "d" * 64,
                                                       self.sessions["2026-11-30"][0]),),
                (pipeline.CatalystEvidence("TEST", "2026-11-30", "NONE",
                                           self.sessions["2026-11-30"][0], "e" * 64),),
                "SPY", self.modules, self.sessions)
        self.assertEqual(result.executions[0]["status"], "NO_FILL")
        self.assertEqual(result.execution_metrics[0]["mean_r_per_signal"], "0")
        self.assertIsNone(result.execution_metrics[0]["mean_r_per_trade"])
        self.assertEqual(result.base_series[0].outcomes, ())

    def test_late_candidate_is_ineligible_under_same_paper_window(self):
        day = "2026-11-30"
        opened = self.sessions[day][0]
        close = opened + datetime.timedelta(minutes=40)
        result = pipeline.generate(
            self.dataset, (pipeline.UniverseMetric("TEST", "50000000", "5", "d" * 64, opened),),
            (pipeline.CatalystEvidence("TEST", day, "NONE", opened, "e" * 64),),
            "SPY", self.modules, {day: (opened, close)})
        orb = next(s for s in result.base_series if s.strategy_id == "ORB_LONG_V1")
        self.assertEqual(len(orb.outcomes), 0)
        oms = load("qie-paper", "oms")
        self.assertEqual(oms.flat_by(close), pipeline.session_window.from_close(close).flat_by)

    def test_unverified_dataset_and_missing_benchmark_fail_closed(self):
        with self.assertRaises(pipeline.ReplayPipelineError):
            pipeline.generate(
                self.dataset._replace(certification_eligible=False), (), (),
                "SPY", self.modules, self.sessions,
            )


if __name__ == "__main__":
    unittest.main()
