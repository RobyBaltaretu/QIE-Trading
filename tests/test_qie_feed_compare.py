import copy
import datetime
import unittest

from _load import load


compare = load("qie-research", "feed_compare")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 12, 3, 14, 30, tzinfo=UTC)
NOW = datetime.datetime(2026, 12, 3, 15, 0, tzinfo=UTC)


def source(feed, bars, captured=NOW):
    return {"provider": "ALPACA", "feed": feed, "timeframe_seconds": 300,
            "price_basis": "RAW", "captured_at": captured.isoformat(),
            "response_hashes": ["a" * 64], "bars": bars}


def bar(symbol, minute, available, close, volume, vwap):
    return {"symbol": symbol,
            "event_start": (START + datetime.timedelta(minutes=minute)).isoformat(),
            "observed_available_at": available.isoformat(),
            "close": close, "volume": volume, "vwap": vwap}


class FeedComparisonTests(unittest.TestCase):
    def test_x1_boundaries_and_incomplete_evidence(self):
        base = dict(pairs=300, signals=40, disagreements=4, vwap_differences_bps=["10"]*40,
                    sip_stops_bps=["10"]*30, correlations={
                        (symbol, key): "0.95" for symbol in compare.SYMBOLS
                        for key in ("rvol", "vwap", "opening_range_bps")})
        result = compare.x1_decision(**base)
        self.assertEqual(result["status"], "REVIEW_ONLY")
        self.assertFalse(result["certification_eligible"])
        for change in (dict(disagreements=5), dict(sip_stops_bps=["9.99999"]*30),
                       dict(correlations={("SPY", "vwap"): "-0.99"})):
            self.assertEqual(compare.x1_decision(**(base | change))["status"], "WATCH_ONLY")
        for change in (dict(pairs=299), dict(correlations={}), dict(sip_stops_bps=[]),
                       dict(signals=0, disagreements=0, sip_stops_bps=[], vwap_differences_bps=[])):
            self.assertEqual(compare.x1_decision(**(base | change))["status"], "INSUFFICIENT_EVIDENCE")
        for change in (dict(disagreements=41), dict(signals=True),
                       dict(correlations={("SPY", "vwap"): "NaN"})):
            with self.assertRaises(compare.FeedComparisonError):
                compare.x1_decision(**(base | change))

    def test_retrospective_coverage_and_no_signal_certification(self):
        iex = source("IEX", [bar("SPY", 0, START + datetime.timedelta(minutes=6),
                                  "100", "100", "100")])
        sip = source("SIP_DELAYED", [
            bar("SPY", 0, START + datetime.timedelta(minutes=20),
                "101", "1000", "100.5"),
            bar("SPY", 5, START + datetime.timedelta(minutes=25),
                "102", "1200", "101.5")])
        report = compare.compare(iex, sip, NOW)
        spy = report["symbols"][0]
        self.assertEqual((spy["matched_bars"], spy["missing_in_iex"]), (1, 1))
        self.assertEqual(spy["matched_iex_volume_fraction"], "0.100000")
        self.assertEqual(spy["close_abs_diff_bps_p50"], "99.0099")
        self.assertFalse(report["certification_eligible"])
        self.assertEqual(report["signal_disagreement_status"], "NOT_EVALUATED")
        self.assertEqual(report["scope"], "RETROSPECTIVE_DIAGNOSTIC_ONLY")

    def test_future_reference_duplicate_and_wrong_feed_fail_closed(self):
        row = bar("SPY", 0, START + datetime.timedelta(minutes=20),
                  "101", "1000", "100.5")
        iex = source("IEX", [bar("SPY", 0, START + datetime.timedelta(minutes=6),
                                  "100", "100", "100")])
        sip = source("SIP_DELAYED", [row])
        with self.assertRaises(compare.FeedComparisonError):
            compare.compare(iex, sip, START + datetime.timedelta(minutes=10))
        duplicated = copy.deepcopy(sip)
        duplicated["bars"].append(row)
        with self.assertRaises(compare.FeedComparisonError):
            compare.compare(iex, duplicated, NOW)
        mislabeled = copy.deepcopy(sip)
        mislabeled["feed"] = "IEX"
        with self.assertRaises(compare.FeedComparisonError):
            compare.compare(iex, mislabeled, NOW)


if __name__ == "__main__":
    unittest.main()
