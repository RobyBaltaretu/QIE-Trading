import datetime
import unittest
from decimal import Decimal

from _load import load


sizing = load("qie-research", "sizing")
policy = load("qie-research", "policy")
pit = load("qie-research", "point_in_time")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 10, 19, 14, 15, tzinfo=UTC)


def fx(**overrides):
    values = {
        "schema_version": pit.FX_SCHEMA,
        "base_currency": "USD",
        "quote_currency": "EUR",
        "event_at": NOW - datetime.timedelta(days=1),
        "available_at": NOW - datetime.timedelta(hours=1),
        "quote_per_base": "0.92",
        "source_hash": "a" * 64,
    }
    values.update(overrides)
    return pit.FxRate(**values)


def request(**overrides):
    values = {
        "schema_version": sizing.SIZING_SCHEMA,
        "request_id": "size-1",
        "mode": sizing.RESEARCH_ONLY,
        "symbol": "AAPL",
        "sector": "TECH",
        "side": "LONG",
        "decision_at": NOW,
        "entry_price_usd": "100",
        "stop_price_usd": "99",
        "current_open_risk_minor": 0,
        "current_daily_loss_minor": 0,
        "current_weekly_loss_minor": 0,
        "current_drawdown_minor": 0,
        "current_gross_exposure_minor": 0,
        "current_symbol_exposure_minor": 0,
        "current_sector_exposure_minor": 0,
        "open_positions": 0,
        "existing_symbol_position": False,
    }
    values.update(overrides)
    return sizing.SizingRequest(**values)


class ResearchSizing(unittest.TestCase):
    def test_symbol_exposure_binds_small_capital_fractional_size(self):
        result = sizing.size_long(request(), policy.DEFAULT_POLICY.risk, fx())
        self.assertEqual(result.outcome, sizing.SizingOutcome.SIZED_RESEARCH)
        self.assertEqual(result.binding_limit, "SYMBOL")
        self.assertEqual(result.quantity, Decimal("0.543478"))
        self.assertLessEqual(result.notional_usd * Decimal("0.92") * 100, Decimal("5000"))
        self.assertLessEqual(result.risk_minor, 100)

    def test_open_risk_reduces_size_and_limit_blocks_when_exhausted(self):
        reduced = sizing.size_long(
            request(current_open_risk_minor=175), policy.DEFAULT_POLICY.risk, fx(),
        )
        self.assertEqual(reduced.binding_limit, "RISK")
        self.assertLessEqual(reduced.risk_minor, 25)
        blocked = sizing.size_long(
            request(current_open_risk_minor=200), policy.DEFAULT_POLICY.risk, fx(),
        )
        self.assertEqual(
            (blocked.outcome, blocked.reason),
            (sizing.SizingOutcome.NO_TRADE, sizing.SizingReason.OPEN_RISK_LIMIT),
        )

    def test_unknown_risk_and_future_fx_fail_closed(self):
        unknown = sizing.size_long(
            request(current_daily_loss_minor=None), policy.DEFAULT_POLICY.risk, fx(),
        )
        self.assertEqual(
            (unknown.outcome, unknown.reason),
            (sizing.SizingOutcome.BLOCK, sizing.SizingReason.UNKNOWN_RISK),
        )
        future = sizing.size_long(
            request(), policy.DEFAULT_POLICY.risk,
            fx(available_at=NOW + datetime.timedelta(seconds=1)),
        )
        self.assertEqual(
            (future.outcome, future.reason),
            (sizing.SizingOutcome.BLOCK, sizing.SizingReason.FX_INVALID),
        )

    def test_daily_weekly_and_drawdown_stops_are_enforced(self):
        cases = (
            ({"current_daily_loss_minor": 300}, sizing.SizingReason.DAILY_LOSS_LIMIT),
            ({"current_weekly_loss_minor": 600}, sizing.SizingReason.WEEKLY_LOSS_LIMIT),
            ({"current_drawdown_minor": 1_000}, sizing.SizingReason.DRAWDOWN_PAUSE),
            ({"current_drawdown_minor": 2_000}, sizing.SizingReason.HARD_DRAWDOWN_STOP),
        )
        for overrides, reason in cases:
            with self.subTest(reason=reason):
                result = sizing.size_long(
                    request(**overrides), policy.DEFAULT_POLICY.risk, fx(),
                )
                self.assertEqual((result.outcome, result.reason), (sizing.SizingOutcome.NO_TRADE, reason))

    def test_short_paper_bad_stop_and_position_count_are_blocked(self):
        cases = (
            (request(side="SHORT"), sizing.SizingOutcome.BLOCK, sizing.SizingReason.SIDE_NOT_ALLOWED),
            (request(mode="PAPER"), sizing.SizingOutcome.BLOCK, sizing.SizingReason.MODE_NOT_ALLOWED),
            (request(stop_price_usd="101"), sizing.SizingOutcome.BLOCK, sizing.SizingReason.STOP_INVALID),
            (request(open_positions=4), sizing.SizingOutcome.NO_TRADE, sizing.SizingReason.POSITION_COUNT_LIMIT),
        )
        for item, outcome, reason in cases:
            with self.subTest(reason=reason):
                result = sizing.size_long(item, policy.DEFAULT_POLICY.risk, fx())
                self.assertEqual((result.outcome, result.reason), (outcome, reason))

    def test_same_input_is_deterministic(self):
        first = sizing.size_long(request(), policy.DEFAULT_POLICY.risk, fx())
        second = sizing.size_long(request(), policy.DEFAULT_POLICY.risk, fx())
        self.assertEqual(first, second)

    def test_bad_price_is_schema_error_not_fx_error(self):
        result = sizing.size_long(
            request(entry_price_usd="not-a-price"), policy.DEFAULT_POLICY.risk, fx(),
        )
        self.assertEqual(
            (result.outcome, result.reason),
            (sizing.SizingOutcome.BLOCK, sizing.SizingReason.SCHEMA_INVALID),
        )


if __name__ == "__main__":
    unittest.main()
