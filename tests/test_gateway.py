import datetime
import math
import unittest

from _load import load


gateway = load("trader-risk", "gateway")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 10, 19, 14, 15, tzinfo=UTC)


def snapshot(side="LONG", bid=364.17, ask=364.18, entry=364.18, stop=358.32,
             target=370.04, event_time=None, received_time=None, **over):
    quote = gateway.QuoteSnapshot(
        "TSLA", bid, ask, event_time or NOW - datetime.timedelta(seconds=2),
        received_time or NOW - datetime.timedelta(seconds=1), "fixture", over.pop("trading_status", "OPEN"),
    )
    values = {
        "schema_version": gateway.SCHEMA_VERSION,
        "snapshot_id": "risk-001",
        "mode": gateway.RESEARCH_ONLY,
        "now": NOW,
        "symbol": "TSLA",
        "side": side,
        "entry": entry,
        "stop": stop,
        "target": target,
        "quote": quote,
        "session_open": True,
        "daily_risk_known": True,
        "evidence_approved": True,
        "kill_switch": False,
    }
    values.update(over)
    return gateway.RiskSnapshot(**values)


class ImmutableContract(unittest.TestCase):
    def test_snapshot_is_immutable_and_hash_is_deterministic(self):
        snap = snapshot()
        with self.assertRaises(AttributeError):
            snap.entry = 1
        self.assertEqual(gateway.snapshot_hash(snap), gateway.snapshot_hash(snap))
        self.assertEqual(len(gateway.snapshot_hash(snap)), 64)
        self.assertNotEqual(gateway.snapshot_hash(snap), gateway.snapshot_hash(snap._replace(entry=364.19)))

    def test_research_pass_has_stable_code_and_never_grants_paper(self):
        result = gateway.evaluate(snapshot())
        self.assertEqual(result.verdict, gateway.Verdict.PASS_RESEARCH)
        self.assertEqual(result.reason_codes, (gateway.ReasonCode.OK_RESEARCH,))
        self.assertNotEqual(result.verdict, gateway.Verdict.PASS_PAPER)


class BoundaryMatrix(unittest.TestCase):
    def assert_reason(self, snap, verdict, code):
        result = gateway.evaluate(snap)
        self.assertEqual((result.verdict, result.reason_codes), (verdict, (code,)))

    def test_long_stop_and_target_equality_or_breach_abstain(self):
        for ask, code in ((358.32, gateway.ReasonCode.STOP_INVALIDATED),
                          (358.00, gateway.ReasonCode.STOP_INVALIDATED),
                          (370.04, gateway.ReasonCode.TARGET_EXHAUSTED),
                          (371.00, gateway.ReasonCode.TARGET_EXHAUSTED)):
            with self.subTest(ask=ask):
                self.assert_reason(snapshot(bid=ask - .01, ask=ask), gateway.Verdict.NO_TRADE, code)

    def test_short_stop_and_target_equality_or_breach_abstain(self):
        for bid, code in ((370.04, gateway.ReasonCode.STOP_INVALIDATED),
                          (371.00, gateway.ReasonCode.STOP_INVALIDATED),
                          (358.32, gateway.ReasonCode.TARGET_EXHAUSTED),
                          (358.00, gateway.ReasonCode.TARGET_EXHAUSTED)):
            with self.subTest(bid=bid):
                self.assert_reason(
                    snapshot(side="SHORT", bid=bid, ask=bid + .01, entry=364.18,
                             stop=370.04, target=358.32),
                    gateway.Verdict.NO_TRADE, code,
                )


class FailClosedInputs(unittest.TestCase):
    def test_nan_and_infinity_are_blocked(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                result = gateway.evaluate(snapshot(ask=value))
                self.assertEqual((result.verdict, result.reason_codes),
                                 (gateway.Verdict.BLOCK, (gateway.ReasonCode.NUMERIC_INVALID,)))
                self.assertEqual(result.snapshot_hash, "INVALID")

    def test_naive_or_future_timestamps_are_blocked(self):
        naive = NOW.replace(tzinfo=None)
        result = gateway.evaluate(snapshot(event_time=naive))
        self.assertEqual(result.reason_codes, (gateway.ReasonCode.TIMESTAMP_INVALID,))
        future = NOW + datetime.timedelta(microseconds=1)
        result = gateway.evaluate(snapshot(event_time=future, received_time=future))
        self.assertEqual(result.reason_codes, (gateway.ReasonCode.QUOTE_FUTURE,))

    def test_stale_crossed_closed_halted_and_unknown_risk_fail_closed(self):
        cases = (
            (snapshot(event_time=NOW - datetime.timedelta(seconds=901),
                      received_time=NOW - datetime.timedelta(seconds=900)),
             gateway.Verdict.NO_TRADE, gateway.ReasonCode.QUOTE_STALE),
            (snapshot(bid=365, ask=364), gateway.Verdict.BLOCK, gateway.ReasonCode.SPREAD_INVALID),
            (snapshot(bid=364, ask=364), gateway.Verdict.BLOCK, gateway.ReasonCode.SPREAD_INVALID),
            (snapshot(symbol="AAPL"), gateway.Verdict.BLOCK, gateway.ReasonCode.SYMBOL_MISMATCH),
            (snapshot(session_open=False), gateway.Verdict.NO_TRADE, gateway.ReasonCode.SESSION_CLOSED),
            (snapshot(trading_status="HALTED"), gateway.Verdict.NO_TRADE, gateway.ReasonCode.TRADING_HALTED),
            (snapshot(daily_risk_known=False), gateway.Verdict.BLOCK, gateway.ReasonCode.DAILY_RISK_UNKNOWN),
            (snapshot(evidence_approved=False), gateway.Verdict.NO_TRADE, gateway.ReasonCode.EVIDENCE_INSUFFICIENT),
            (snapshot(kill_switch=True), gateway.Verdict.BLOCK, gateway.ReasonCode.KILL_SWITCH_ACTIVE),
            (snapshot(mode="PAPER"), gateway.Verdict.BLOCK, gateway.ReasonCode.MODE_NOT_ALLOWED),
        )
        for snap, verdict, code in cases:
            with self.subTest(code=code):
                result = gateway.evaluate(snap)
                self.assertEqual((result.verdict, result.reason_codes), (verdict, (code,)))

    def test_invalid_side_geometry_is_integrity_block_not_signal_abstention(self):
        result = gateway.evaluate(snapshot(stop=365, target=370))
        self.assertEqual((result.verdict, result.reason_codes),
                         (gateway.Verdict.BLOCK, (gateway.ReasonCode.NUMERIC_INVALID,)))
