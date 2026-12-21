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
    def test_adr_0006_exposure_boundaries_and_usd_ceiling(self):
        def size(price="60", **over):
            return sizing.size_long(
                request(entry_price_usd=price, stop_price_usd="59.5", **over),
                policy.DEFAULT_POLICY.risk, fx(quote_per_base="1"), fractional_precision=0)
        self.assertEqual(size().quantity, Decimal(1))
        self.assertEqual(size("60.01").quantity, Decimal(1))
        for dimension, limit in (("symbol", 15000), ("sector", 25000), ("gross", 40000)):
            field = "current_" + dimension + "_exposure_minor"
            with self.subTest(dimension=dimension):
                self.assertEqual(size(**{field: limit - 6000}).quantity, Decimal(1))
                self.assertEqual(size(**{field: limit - 5999}).outcome, sizing.SizingOutcome.NO_TRADE)

    def test_whole_share_cannot_exceed_one_even_with_caller_override(self):
        for limit in (None, 1, 100):
            result = sizing.size_long(request(entry_price_usd="10", stop_price_usd="9.85"),
                                      policy.DEFAULT_POLICY.risk, fx(),
                                      fractional_precision=0, maximum_quantity=limit)
            self.assertEqual(result.quantity, Decimal(1))

    def test_risk_binds_fractional_research_size_under_500_eur_capital(self):
        result = sizing.size_long(
            request(entry_price_usd="40", stop_price_usd="39"),
            policy.DEFAULT_POLICY.risk, fx())
        self.assertEqual(result.outcome, sizing.SizingOutcome.SIZED_RESEARCH)
        self.assertEqual(result.binding_limit, "RISK")
        self.assertEqual(result.quantity, Decimal("0.826086"))
        self.assertLessEqual(result.notional_usd * Decimal("0.92") * 100, Decimal("15000"))
        self.assertLessEqual(result.risk_minor, 100)
        raw_stop_risk = (Decimal("40") - Decimal("39")) * result.quantity * Decimal("0.92") * 100
        self.assertGreaterEqual(Decimal(result.risk_minor), raw_stop_risk * Decimal("1.25") + 5)

    def test_one_share_filters_observed_prices(self):
        prices = ("735.48", "345.95", "465.85", "147.975", "667.59")
        for price in prices:
            with self.subTest(price=price):
                entry = Decimal(price)
                result = sizing.size_long(
                    request(entry_price_usd=price,
                            stop_price_usd=str(entry * Decimal("0.995"))),
                    policy.DEFAULT_POLICY.risk, fx(), fractional_precision=0,
                    maximum_quantity=1,
                )
                expected = (sizing.SizingOutcome.SIZED_RESEARCH if price == "147.975"
                            else sizing.SizingOutcome.NO_TRADE)
                self.assertEqual(result.outcome, expected)
        affordable = sizing.size_long(
            request(entry_price_usd="40", stop_price_usd="39.5"),
            policy.DEFAULT_POLICY.risk, fx(), fractional_precision=0,
            maximum_quantity=1,
        )
        self.assertEqual((affordable.outcome, affordable.quantity),
                         (sizing.SizingOutcome.SIZED_RESEARCH, Decimal("1")))
        wide_stop = sizing.size_long(
            request(entry_price_usd="40", stop_price_usd="38"),
            policy.DEFAULT_POLICY.risk, fx(), fractional_precision=0,
            maximum_quantity=1,
        )
        self.assertEqual(wide_stop.outcome, sizing.SizingOutcome.NO_TRADE)

    def test_open_risk_reduces_size_and_limit_blocks_when_exhausted(self):
        reduced = sizing.size_long(
            request(entry_price_usd="40", stop_price_usd="39",
                    current_open_risk_minor=125), policy.DEFAULT_POLICY.risk, fx(),
        )
        self.assertEqual(reduced.binding_limit, "RISK")
        self.assertLessEqual(reduced.risk_minor, 75)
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

    def test_stale_and_implausible_fx_block_before_sizing(self):
        cases = (
            fx(event_at=NOW - datetime.timedelta(days=400)),
            fx(event_at=NOW - datetime.timedelta(hours=96)),
            fx(quote_per_base="0.0001"),
            fx(quote_per_base="100"),
        )
        for rate in cases:
            with self.subTest(rate=rate):
                result = sizing.size_long(
                    request(entry_price_usd="40", stop_price_usd="39.2"),
                    policy.DEFAULT_POLICY.risk, rate, fractional_precision=0,
                    maximum_quantity=1)
                self.assertEqual((result.outcome, result.reason),
                                 (sizing.SizingOutcome.BLOCK, sizing.SizingReason.FX_INVALID))

    def test_absolute_usd_symbol_cap_blocks_even_when_eur_cap_allows(self):
        rate = fx(quote_per_base="0.5")
        accepted = sizing.size_long(
            request(entry_price_usd="150", stop_price_usd="149.5"),
            policy.DEFAULT_POLICY.risk, rate, fractional_precision=0, maximum_quantity=1)
        rejected = sizing.size_long(
            request(entry_price_usd="150.01", stop_price_usd="149.51"),
            policy.DEFAULT_POLICY.risk, rate, fractional_precision=0, maximum_quantity=1)
        self.assertEqual((accepted.outcome, accepted.quantity),
                         (sizing.SizingOutcome.SIZED_RESEARCH, Decimal("1")))
        self.assertEqual(rejected.outcome, sizing.SizingOutcome.NO_TRADE)

    def test_whole_share_still_obeys_eur_ceiling_and_risk(self):
        def size(entry, rate, distance="0.50"):
            return sizing.size_long(
                request(entry_price_usd=entry, stop_price_usd=str(Decimal(entry) - Decimal(distance))),
                policy.DEFAULT_POLICY.risk, fx(quote_per_base=rate), fractional_precision=0)
        self.assertEqual(size("125", "1.20").quantity, Decimal(1))
        self.assertEqual(size("125.01", "1.20").outcome, sizing.SizingOutcome.NO_TRADE)
        self.assertEqual(size("138.36", "0.934230194320").quantity, Decimal(1))
        self.assertEqual(size("138.36", "0.80", "2").outcome, sizing.SizingOutcome.NO_TRADE)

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

    def test_remaining_loss_budgets_include_open_risk_and_tail_floor(self):
        cases = (
            ({"current_daily_loss_minor": 299}, sizing.SizingReason.DAILY_LOSS_LIMIT),
            ({"current_weekly_loss_minor": 599}, sizing.SizingReason.WEEKLY_LOSS_LIMIT),
            ({"current_drawdown_minor": 999}, sizing.SizingReason.DRAWDOWN_PAUSE),
            ({"current_drawdown_minor": 1_999}, sizing.SizingReason.DRAWDOWN_PAUSE),
            ({"current_daily_loss_minor": 250, "current_open_risk_minor": 50},
             sizing.SizingReason.DAILY_LOSS_LIMIT),
        )
        for state, expected in cases:
            with self.subTest(state=state):
                result = sizing.size_long(
                    request(entry_price_usd="40", stop_price_usd="39.2", **state),
                    policy.DEFAULT_POLICY.risk, fx(), fractional_precision=0,
                    maximum_quantity=1)
                self.assertEqual((result.outcome, result.reason),
                                 (sizing.SizingOutcome.NO_TRADE, expected))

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
