import datetime
import unittest

from _load import load


pit = load("qie-research", "point_in_time")
strategies = load("qie-research", "strategies")
UTC = datetime.timezone.utc
OPEN = datetime.datetime(2026, 7, 6, 13, 30, tzinfo=UTC)
CLOSE = datetime.datetime(2026, 7, 6, 20, 0, tzinfo=UTC)


def make_bars(count=21, last=None):
    rows = []
    for index in range(count):
        start = OPEN + datetime.timedelta(minutes=5 * index)
        base = 100 + index * 0.05
        values = (base, base + 0.2, base - 0.2, base + 0.1)
        if index == count - 1 and last:
            values = last
        rows.append(pit.MarketBar(
            "SPY", "ARCX", "IEX", 300, start, start + datetime.timedelta(minutes=5),
            start + datetime.timedelta(minutes=5, seconds=1), *values,
            1000 + index * 10, 100 + index, "RAW", "ca-v1",
        ))
    return tuple(rows)


def context(rows, **overrides):
    values = {
        "symbol": "SPY",
        "decision_at": rows[-1].available_at + datetime.timedelta(seconds=1),
        "session_open": OPEN,
        "session_close": CLOSE,
        "bars": rows,
        "market_snapshot_hash": "a" * 64,
        "feature_vector_hash": "b" * 64,
        "regime_result_hash": "c" * 64,
        "regime_primary": "UPWARD_TREND",
        "regime_compatibility": "COMPATIBLE",
        "catalyst_state": "NONE",
        "relative_volume20": "1.2",
    }
    values.update(overrides)
    return strategies.StrategyContext(**values)


class StrategyTests(unittest.TestCase):
    def test_orb_candidate_requires_complete_range_and_confirmed_close(self):
        rows = list(make_bars(4))
        opening_high = max(row.high for row in rows[:3])
        row = rows[-1]
        rows[-1] = row._replace(open=opening_high, high=opening_high + 1,
                                low=opening_high - 0.1, close=opening_high + 0.8)
        signal = strategies.orb_long(context(tuple(rows)))
        self.assertEqual(signal.status, strategies.SignalStatus.CANDIDATE)
        self.assertTrue(strategies.validate_signal(signal))

    def test_orb_rejects_missing_middle_bar_instead_of_imputing(self):
        rows = list(make_bars(4))
        rows.pop(1)
        with self.assertRaises(strategies.StrategyError):
            strategies.orb_long(context(tuple(rows)))

    def test_orb_no_breakout_and_low_volume_abstain(self):
        no_breakout = strategies.orb_long(context(make_bars(4)))
        self.assertEqual(no_breakout.status, strategies.SignalStatus.NO_TRADE)
        low_volume = strategies.orb_long(context(make_bars(4), relative_volume20="0.5"))
        self.assertEqual(low_volume.reasons, ("RELATIVE_VOLUME_TOO_LOW",))

    def test_orb_does_not_repeat_an_old_breakout(self):
        rows = list(make_bars(5))
        opening_high = max(row.high for row in rows[:3])
        rows[3] = rows[3]._replace(
            open=opening_high, high=opening_high + 1, low=opening_high - 0.1,
            close=opening_high + 0.8,
        )
        rows[4] = rows[4]._replace(
            open=opening_high + 0.8, high=opening_high + 1.1,
            low=opening_high + 0.7, close=opening_high + 0.9,
        )
        signal = strategies.orb_long(context(tuple(rows)))
        self.assertEqual(signal.reasons, ("BREAKOUT_ALREADY_OCCURRED",))

    def test_vwap_pullback_touch_and_reclaim_candidate(self):
        rows = list(make_bars())
        rows[-1] = rows[-1]._replace(open=101.0, high=101.5, low=100.2, close=101.3)
        signal = strategies.vwap_pullback_long(context(tuple(rows)))
        self.assertEqual(signal.status, strategies.SignalStatus.CANDIDATE)
        self.assertTrue(strategies.validate_signal(signal))

    def test_mean_reversion_requires_sideways_and_bullish_below_vwap(self):
        rows = list(make_bars())
        rows[-1] = rows[-1]._replace(open=99.0, high=99.7, low=98.8, close=99.5)
        signal = strategies.mean_reversion_long(context(
            tuple(rows), regime_primary="SIDEWAYS",
        ))
        self.assertEqual(signal.status, strategies.SignalStatus.CANDIDATE)
        incompatible = strategies.mean_reversion_long(context(
            tuple(rows), regime_primary="UPWARD_TREND",
            regime_compatibility="INCOMPATIBLE",
        ))
        self.assertEqual(incompatible.status, strategies.SignalStatus.NO_TRADE)

    def test_unknown_regime_or_catalyst_abstains(self):
        unknown = strategies.orb_long(context(
            make_bars(4), regime_compatibility="UNKNOWN",
        ))
        self.assertEqual(unknown.status, strategies.SignalStatus.NO_TRADE)
        catalyst = strategies.orb_long(context(
            make_bars(4), catalyst_state="UNKNOWN",
        ))
        self.assertEqual(catalyst.status, strategies.SignalStatus.NO_TRADE)

    def test_future_reordered_and_tampered_inputs_fail_closed(self):
        rows = make_bars()
        with self.assertRaises(strategies.StrategyError):
            strategies.vwap_pullback_long(context(
                rows, decision_at=rows[-1].event_end,
            ))
        with self.assertRaises(strategies.StrategyError):
            strategies.vwap_pullback_long(context(tuple(reversed(rows))))
        signal = strategies.vwap_pullback_long(context(
            tuple(list(rows[:-1]) + [rows[-1]._replace(high=101.5, low=100.2, close=101.3)]),
        ))
        with self.assertRaises(strategies.StrategyError):
            strategies.validate_signal(signal._replace(reasons=("TAMPERED",)))
        with self.assertRaises(strategies.StrategyError):
            strategies.vwap_pullback_long(context(make_bars(22)[1:]))
        with self.assertRaises(strategies.StrategyError):
            strategies.orb_long(context(make_bars(4), catalyst_state="INVALID"))


if __name__ == "__main__":
    unittest.main()
