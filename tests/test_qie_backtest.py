import datetime
import unittest
from decimal import Decimal

from _load import load


backtest = load("qie-research", "backtest")
pit = load("qie-research", "point_in_time")
UTC = datetime.timezone.utc
BASE = datetime.datetime(2026, 10, 19, 14, 30, tzinfo=UTC)
AS_OF = BASE + datetime.timedelta(hours=1)
HASH = "c" * 64


def bar(index, **overrides):
    start = BASE + datetime.timedelta(minutes=5 * index)
    values = {
        "symbol": "AAPL",
        "venue": "CONSOLIDATED",
        "feed": "sip",
        "timeframe_seconds": 300,
        "event_start": start,
        "event_end": start + datetime.timedelta(minutes=5),
        "available_at": start + datetime.timedelta(minutes=5, seconds=1),
        "open": 100.0,
        "high": 100.4,
        "low": 99.8,
        "close": 100.1,
        "volume": 10_000.0,
        "trade_count": 500,
        "price_basis": "RAW",
        "corporate_action_version": "ca-v1",
    }
    values.update(overrides)
    return pit.MarketBar(**values)


def dataset(bars):
    return backtest.build_replay_dataset("replay-1", bars, AS_OF, HASH, "d" * 64)


def plan(**overrides):
    values = {
        "schema_version": backtest.PLAN_SCHEMA,
        "signal_id": "signal-1",
        "mode": backtest.RESEARCH_ONLY,
        "symbol": "AAPL",
        "side": "LONG",
        "decision_at": BASE + datetime.timedelta(minutes=5),
        "entry_valid_until": BASE + datetime.timedelta(minutes=25),
        "flat_by": BASE + datetime.timedelta(minutes=25),
        "stop_price": "99",
        "target_price": "102",
        "risk_budget_quote": "1",
        "max_notional_quote": "50",
        "market_snapshot_hash": "d" * 64,
    }
    values.update(overrides)
    return backtest.TradePlan(**values)


COSTS = backtest.CostModel("0", "2", "3", "0.1", "0")
ASSUMPTIONS = backtest.ExecutionAssumptions(1, 6, "1")


class ReplayValidation(unittest.TestCase):
    def test_dataset_is_hash_bound_and_requires_contiguous_raw_bars(self):
        replay = dataset((bar(0), bar(1), bar(2)))
        self.assertTrue(backtest.validate_replay_dataset(replay))
        with self.assertRaises(backtest.BacktestError) as mutated:
            backtest.validate_replay_dataset(replay._replace(bars=(bar(0), bar(1, close=100.2), bar(2))))
        self.assertEqual(mutated.exception.reason, backtest.ReplayReason.HASH_MISMATCH)
        with self.assertRaises(backtest.BacktestError) as missing:
            dataset((bar(0), bar(2)))
        self.assertEqual(missing.exception.reason, backtest.ReplayReason.DATA_INCOMPLETE)
        with self.assertRaises(backtest.BacktestError):
            dataset((bar(0, price_basis="ADJUSTED"),))

    def test_nonresearch_short_and_symbol_mismatch_are_rejected(self):
        replay = dataset(tuple(bar(index) for index in range(6)))
        cases = (
            (plan(mode="PAPER"), backtest.ReplayReason.MODE_NOT_ALLOWED),
            (plan(side="SHORT"), backtest.ReplayReason.PLAN_INVALID),
            (plan(symbol="MSFT"), backtest.ReplayReason.SYMBOL_MISMATCH),
        )
        for item, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(backtest.BacktestError) as caught:
                    backtest.simulate_trade(item, replay, COSTS, ASSUMPTIONS)
                self.assertEqual(caught.exception.reason, reason)

    def test_plan_is_bound_to_its_predecision_snapshot(self):
        replay = dataset(tuple(bar(index) for index in range(6)))
        with self.assertRaises(backtest.BacktestError) as caught:
            backtest.simulate_trade(
                plan(market_snapshot_hash="e" * 64), replay, COSTS, ASSUMPTIONS,
            )
        self.assertEqual(caught.exception.reason, backtest.ReplayReason.HASH_MISMATCH)

    def test_flat_by_is_mandatory_and_after_decision(self):
        replay = dataset(tuple(bar(index) for index in range(6)))
        for invalid in (None, BASE + datetime.timedelta(minutes=5)):
            with self.subTest(flat_by=invalid):
                with self.assertRaises(backtest.BacktestError) as caught:
                    backtest.simulate_trade(plan(flat_by=invalid), replay, COSTS, ASSUMPTIONS)
                self.assertEqual(caught.exception.reason, backtest.ReplayReason.PLAN_INVALID)


class DeterministicExecution(unittest.TestCase):
    def test_limit_touch_and_ambiguous_high(self):
        for opening, low, close, reason in (
                (101, 100, 101, "FLAT_BY"), (101, 100, 102, "TARGET"),
                (101, 99, 102, "STOP"), (98, 97, 101, "STOP"),
                (99.9, 99.8, 101, "TARGET"), (101, 100.01, 101, "NO_ENTRY")):
            with self.subTest(opening=opening, low=low):
                bars = tuple(bar(i, open=opening, high=103, low=low, close=close)
                             if i == 2 else bar(i) for i in range(6))
                p = plan(entry_limit="100", entry_valid_until=bars[2].event_end)
                result = backtest.simulate_trade(p, dataset(bars), COSTS, ASSUMPTIONS)
                self.assertEqual(result.reason.value, reason)
                if reason != "NO_ENTRY":
                    self.assertEqual(result.entry_reference, 100)
                if opening == 98:
                    self.assertEqual(result.exit_reference, 98)

    def test_one_share_tick_spread_and_fees(self):
        def cost(spread):
            return backtest._cost_breakdown(Decimal("8.76"), Decimal("8.64"),
                                            Decimal(1), backtest.measured_costs(spread))
        cheap = cost("1")
        self.assertEqual(cheap.spread, Decimal("0.01"))
        self.assertEqual(cheap.regulatory, Decimal("0.01"))
        self.assertGreaterEqual(cheap.total / Decimal("0.12"), Decimal("0.25"))
        self.assertGreater(cost("30").total, cheap.total)
        with self.assertRaises(backtest.BacktestError):
            cost("NaN")

    def test_cheap_stock_does_not_scale_to_multiple_shares(self):
        bars = tuple(bar(i, open=10, low=9.99, high=10.05, close=10) for i in range(6))
        signal = plan(stop_price="9.90", target_price="10.20", entry_limit="10", max_notional_quote="60")
        result = backtest.simulate_trade(signal, dataset(bars), COSTS, backtest.ExecutionAssumptions(1, 0, "1"))
        self.assertEqual(result.quantity, 1)
        self.assertEqual(result.costs, backtest._cost_breakdown(Decimal("10"), Decimal("10"), Decimal(1), COSTS))

    def test_entry_is_strictly_after_decision_latency(self):
        bars = tuple(bar(index, high=103 if index == 3 else 100.4) for index in range(6))
        result = backtest.simulate_trade(plan(), dataset(bars), COSTS, ASSUMPTIONS)
        self.assertEqual(result.outcome, backtest.ReplayOutcome.COMPLETED)
        self.assertEqual(result.entry_at, BASE + datetime.timedelta(minutes=10))
        self.assertEqual(result.reason, backtest.ReplayReason.TARGET)

    def test_same_bar_stop_and_target_resolves_stop_first(self):
        bars = tuple(
            bar(index, high=103, low=98.5) if index == 2 else bar(index)
            for index in range(6)
        )
        result = backtest.simulate_trade(plan(), dataset(bars), COSTS, ASSUMPTIONS)
        self.assertEqual(result.reason, backtest.ReplayReason.STOP)
        self.assertEqual(result.exit_reference, Decimal("99"))

    def test_gap_through_stop_fills_at_worse_open(self):
        bars = tuple(
            bar(index, open=98, high=99, low=97, close=98.5) if index == 3 else bar(index)
            for index in range(6)
        )
        result = backtest.simulate_trade(plan(), dataset(bars), COSTS, ASSUMPTIONS)
        self.assertEqual(result.reason, backtest.ReplayReason.STOP)
        self.assertEqual(result.exit_reference, Decimal("98"))

    def test_costs_are_explicit_and_can_turn_a_gross_win_negative(self):
        expensive = backtest.CostModel("5", "10", "10", "1", "0.02")
        tiny_target = plan(target_price="100.05")
        bars = tuple(
            bar(index, high=100.1, low=99.5) for index in range(6)
        )
        result = backtest.simulate_trade(tiny_target, dataset(bars), expensive, ASSUMPTIONS)
        self.assertGreater(result.gross_pnl, 0)
        self.assertGreater(result.costs.total, result.gross_pnl)
        self.assertLess(result.net_pnl, 0)

    def test_entry_expiry_does_not_close_position_and_data_exhaustion_abstains(self):
        expiring = plan(entry_valid_until=BASE + datetime.timedelta(minutes=16))
        complete = dataset(tuple(bar(index) for index in range(6)))
        expired = backtest.simulate_trade(expiring, complete, COSTS, ASSUMPTIONS)
        self.assertEqual(expired.reason, backtest.ReplayReason.FLAT_BY)
        self.assertEqual(expired.exit_at, BASE + datetime.timedelta(minutes=25))
        self.assertEqual(expired.exit_reference, Decimal("100.0"))
        short = dataset(tuple(bar(index) for index in range(3)))
        incomplete = backtest.simulate_trade(plan(entry_valid_until=BASE + datetime.timedelta(minutes=15)), short, COSTS, ASSUMPTIONS)
        self.assertEqual(
            (incomplete.outcome, incomplete.reason),
            (backtest.ReplayOutcome.ABSTAIN, backtest.ReplayReason.DATA_INCOMPLETE),
        )

    def test_target_after_entry_expiry_is_counted(self):
        rows = tuple(bar(index, high=103 if index == 4 else 100.4)
                     for index in range(6))
        result = backtest.simulate_trade(
            plan(entry_valid_until=BASE + datetime.timedelta(minutes=16)),
            dataset(rows), COSTS, ASSUMPTIONS,
        )
        self.assertEqual(result.reason, backtest.ReplayReason.TARGET)
        self.assertEqual(result.exit_at, BASE + datetime.timedelta(minutes=25))

    def test_flat_by_matches_paper_deadline(self):
        from _load import load
        oms = load("qie-paper", "oms")
        session_close = BASE + datetime.timedelta(minutes=30)
        self.assertEqual(plan().flat_by, oms.flat_by(session_close))

    def test_unobservable_intrabar_flat_by_abstains(self):
        replay = dataset(tuple(bar(index) for index in range(6)))
        result = backtest.simulate_trade(
            plan(flat_by=BASE + datetime.timedelta(minutes=23)),
            replay, COSTS, ASSUMPTIONS,
        )
        self.assertEqual((result.outcome, result.reason),
                         (backtest.ReplayOutcome.ABSTAIN,
                          backtest.ReplayReason.DATA_INCOMPLETE))

    def test_same_input_is_bit_for_bit_deterministic(self):
        replay = dataset(tuple(bar(index, high=103 if index == 4 else 100.4) for index in range(6)))
        first = backtest.simulate_trade(plan(), replay, COSTS, ASSUMPTIONS)
        second = backtest.simulate_trade(plan(), replay, COSTS, ASSUMPTIONS)
        self.assertEqual(first, second)

    def test_minimum_notional_and_budget_can_force_abstention(self):
        replay = dataset(tuple(bar(index) for index in range(6)))
        too_small = backtest.simulate_trade(
            plan(risk_budget_quote="0.0001", max_notional_quote="0.5"),
            replay, COSTS, ASSUMPTIONS,
        )
        self.assertEqual(too_small.outcome, backtest.ReplayOutcome.ABSTAIN)
        self.assertIn(too_small.reason, {
            backtest.ReplayReason.INSUFFICIENT_RISK_BUDGET,
            backtest.ReplayReason.INSUFFICIENT_NOTIONAL,
        })


if __name__ == "__main__":
    unittest.main()
