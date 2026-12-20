import datetime
import unittest

from _load import load


pit = load("qie-research", "point_in_time")
policy = load("qie-research", "policy")
UTC = datetime.timezone.utc
DECISION = datetime.datetime(2026, 10, 19, 14, 46, tzinfo=UTC)
HASH = "a" * 64


def source(feed="sip"):
    return pit.SourceRecord(
        "ALPACA", "dataset-1", feed, DECISION + datetime.timedelta(days=1),
        "https://data.alpaca.markets/v2/stocks/bars", HASH, "provider-terms",
    )


def bar(index=0, **overrides):
    start = datetime.datetime(2026, 10, 19, 14, 30, tzinfo=UTC) + datetime.timedelta(minutes=5 * index)
    values = {
        "symbol": "AAPL",
        "venue": "CONSOLIDATED",
        "feed": "sip",
        "timeframe_seconds": 300,
        "event_start": start,
        "event_end": start + datetime.timedelta(minutes=5),
        "available_at": start + datetime.timedelta(minutes=5, seconds=1),
        "open": 100.0 + index,
        "high": 101.0 + index,
        "low": 99.0 + index,
        "close": 100.5 + index,
        "volume": 10_000.0,
        "trade_count": 500,
        "price_basis": "RAW",
        "corporate_action_version": "ca-v1",
    }
    values.update(overrides)
    return pit.MarketBar(**values)


def candidate(symbol, volume, **overrides):
    values = {
        "symbol": symbol,
        "as_of": DECISION - datetime.timedelta(minutes=1),
        "asset_type": "STOCK",
        "sector": "TECH",
        "active": True,
        "tradable": True,
        "fractionable": True,
        "price_usd": 30.0,
        "history_sessions": 250,
        "median_dollar_volume_usd": volume,
        "median_spread_bps": 5.0,
        "leveraged_or_inverse": False,
        "corporate_action_clear": True,
    }
    values.update(overrides)
    return pit.UniverseCandidate(**values)


class MarketSnapshots(unittest.TestCase):
    def test_valid_snapshot_is_immutable_and_hash_verified(self):
        snapshot = pit.build_market_snapshot(
            "snapshot-1", (bar(0), bar(1), bar(2)), source(), DECISION,
            "universe-1", required_bars=3, max_age_seconds=300,
        )
        self.assertTrue(pit.validate_market_snapshot(snapshot))
        self.assertEqual(snapshot.symbol, "AAPL")
        self.assertEqual(snapshot.bars_hash, pit.canonical_hash(snapshot.bars))
        with self.assertRaises(AttributeError):
            snapshot.feed = "iex"

    def test_future_duplicate_reordered_and_missing_bars_fail_closed(self):
        cases = (
            ((bar(0), bar(1, available_at=DECISION + datetime.timedelta(seconds=1))), pit.DataReason.FUTURE_DATA),
            ((bar(0), bar(0)), pit.DataReason.DUPLICATE_DATA),
            ((bar(1), bar(0)), pit.DataReason.DATA_REORDERED),
            ((bar(0), bar(2)), pit.DataReason.DATA_INCOMPLETE),
        )
        for bars, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(pit.PointInTimeError) as caught:
                    pit.build_market_snapshot("s", bars, source(), DECISION, "u")
                self.assertEqual(caught.exception.reason, reason)

    def test_bad_ohlc_feed_hash_and_stale_data_fail_closed(self):
        with self.assertRaises(pit.PointInTimeError) as bad_ohlc:
            pit.build_market_snapshot("s", (bar(high=98),), source(), DECISION, "u")
        self.assertEqual(bad_ohlc.exception.reason, pit.DataReason.NUMERIC_INVALID)
        with self.assertRaises(pit.PointInTimeError) as feed:
            pit.build_market_snapshot("s", (bar(),), source("iex"), DECISION, "u")
        self.assertEqual(feed.exception.reason, pit.DataReason.FEED_MISMATCH)
        with self.assertRaises(pit.PointInTimeError) as stale:
            pit.build_market_snapshot("s", (bar(),), source(), DECISION, "u", max_age_seconds=60)
        self.assertEqual(stale.exception.reason, pit.DataReason.DATA_STALE)

    def test_snapshot_mutation_is_detected(self):
        snapshot = pit.build_market_snapshot("s", (bar(),), source(), DECISION, "u")
        mutated = snapshot._replace(bars=(bar(close=100.75),))
        with self.assertRaises(pit.PointInTimeError) as caught:
            pit.validate_market_snapshot(mutated)
        self.assertEqual(caught.exception.reason, pit.DataReason.SOURCE_INVALID)


class UniverseSelection(unittest.TestCase):
    def test_selection_is_predecision_filtered_ranked_and_capped(self):
        candidates = [candidate("S%02d" % index, 100_000_000 - index) for index in range(30)]
        candidates.extend((
            candidate("PENNY", 1_000_000_000, price_usd=1.0),
            candidate("ILLIQ", 1_000, median_dollar_volume_usd=1_000),
            candidate("LEV", 2_000_000_000, leveraged_or_inverse=True),
            candidate("NOFRAC", 2_000_000_000, fractionable=False),
        ))
        snapshot = pit.select_universe(candidates, DECISION, policy.DEFAULT_POLICY.universe)
        self.assertEqual(len(snapshot.selected_symbols), 25)
        self.assertEqual(snapshot.selected_symbols[:2], ("NOFRAC", "S00"))
        self.assertNotIn("PENNY", snapshot.selected_symbols)
        self.assertNotIn("LEV", snapshot.selected_symbols)
        self.assertEqual(snapshot.candidate_hash, pit.canonical_hash(tuple(candidates)))

    def test_price_and_spread_bounds_precede_ranking(self):
        candidates = (
            candidate("HIGH", 90_000_000, price_usd=150.01),
            candidate("ZERO", 80_000_000, median_spread_bps=0),
            candidate("EDGE", 70_000_000, price_usd=150, median_spread_bps=20),
            candidate("WIDE", 60_000_000, median_spread_bps=20.01),
            candidate("MIN", 50_000_000, price_usd=5),
        )
        result = pit.select_universe(candidates, DECISION, policy.DEFAULT_POLICY.universe)
        self.assertEqual(result.selected_symbols, ("EDGE", "MIN"))

    def test_future_or_duplicate_candidate_fails_closed(self):
        with self.assertRaises(pit.PointInTimeError) as future:
            pit.select_universe(
                (candidate("AAPL", 100_000_000, as_of=DECISION + datetime.timedelta(seconds=1)),),
                DECISION, policy.DEFAULT_POLICY.universe,
            )
        self.assertEqual(future.exception.reason, pit.DataReason.FUTURE_DATA)
        with self.assertRaises(pit.PointInTimeError) as duplicate:
            pit.select_universe(
                (candidate("AAPL", 100_000_000), candidate("aapl", 90_000_000)),
                DECISION, policy.DEFAULT_POLICY.universe,
            )
        self.assertEqual(duplicate.exception.reason, pit.DataReason.DUPLICATE_DATA)


class PointInTimeFx(unittest.TestCase):
    def test_usd_to_eur_uses_available_sourced_rate(self):
        rate = pit.FxRate(
            pit.FX_SCHEMA, "USD", "EUR", DECISION - datetime.timedelta(days=1),
            DECISION - datetime.timedelta(hours=1), "0.92", "b" * 64,
        )
        self.assertEqual(pit.usd_to_eur_minor("10.005", rate, DECISION), 920)

    def test_future_or_unsourced_fx_is_rejected(self):
        future = pit.FxRate(
            pit.FX_SCHEMA, "USD", "EUR", DECISION, DECISION + datetime.timedelta(seconds=1),
            "0.92", "b" * 64,
        )
        with self.assertRaises(pit.PointInTimeError) as caught:
            pit.usd_to_eur_minor(10, future, DECISION)
        self.assertEqual(caught.exception.reason, pit.DataReason.FUTURE_DATA)
        bad_hash = future._replace(available_at=DECISION, source_hash="unknown")
        with self.assertRaises(pit.PointInTimeError) as caught:
            pit.usd_to_eur_minor(10, bad_hash, DECISION)
        self.assertEqual(caught.exception.reason, pit.DataReason.FX_INVALID)


if __name__ == "__main__":
    unittest.main()
