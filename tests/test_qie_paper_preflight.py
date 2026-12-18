import datetime
import unittest

from _load import load


preflight = load("qie-paper", "preflight")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def input_value(**overrides):
    account = preflight.AccountSnapshot(
        "paper-api.alpaca.markets", "ACTIVE", False, False, False,
        "100000", NOW, "a" * 64,
    )
    asset = preflight.AssetSnapshot("TEST", True, True, True, "us_equity", NOW, "b" * 64)
    clock = preflight.ClockSnapshot(True, NOW, NOW + datetime.timedelta(hours=1), "c" * 64)
    data = preflight.DataHealth("IEX", True, 0, NOW, 5, "d" * 64)
    state = preflight.LocalBrokerState(0, 0, 0, 0, True, False)
    values = {
        "recommendation_hash": "e" * 64,
        "recommendation_status": "READY_FOR_OWNER_PAPER_APPROVAL",
        "symbol": "TEST", "expires_at": NOW + datetime.timedelta(minutes=5),
        "expected_notional_usd": "40", "credentials_present": True,
        "execution_config_valid": True, "account": account, "asset": asset,
        "clock": clock, "data_health": data, "broker_state": state, "quantity": "1",
    }
    values.update(overrides)
    return preflight.PreflightInput(**values)


class PreflightTests(unittest.TestCase):
    def test_whole_share_only_regardless_of_fractionability(self):
        for flag in (True, False):
            asset = input_value().asset._replace(fractionable=flag)
            check = preflight.evaluate_preflight
            self.assertEqual(check(input_value(asset=asset), NOW).status, preflight.PreflightStatus.READY)
            for qty in ("0", "0.5", "2", "1.0000000000000001"):
                self.assertIn("ONE_SHARE_LIMIT", check(input_value(asset=asset, quantity=qty), NOW).reasons)
            for field in ("active", "tradable"):
                bad = asset._replace(**{field: False})
                self.assertIn("ASSET_NOT_ELIGIBLE", check(input_value(asset=bad), NOW).reasons)

    def test_entry_cannot_outlive_calendar_cutoff(self):
        for close in (NOW.replace(hour=21), NOW.replace(hour=18)):
            at = close - datetime.timedelta(minutes=16)
            base = input_value()
            item = base._replace(
                expires_at=close - datetime.timedelta(minutes=15),
                account=base.account._replace(captured_at=at),
                asset=base.asset._replace(captured_at=at),
                clock=base.clock._replace(captured_at=at, next_close=close),
                data_health=base.data_health._replace(last_event_at=at))
            self.assertEqual(preflight.evaluate_preflight(item, at).status, preflight.PreflightStatus.READY)
            late = item._replace(expires_at=item.expires_at + datetime.timedelta(seconds=1))
            self.assertIn("ENTRY_WINDOW_CLOSED", preflight.evaluate_preflight(late, at).reasons)

    def test_all_checks_pass(self):
        report = preflight.evaluate_preflight(input_value(), NOW)
        self.assertEqual(report.status, preflight.PreflightStatus.READY)
        with self.assertRaises(preflight.PreflightError):
            preflight.validate_report(report)

    def test_live_endpoint_credentials_gap_unknown_and_position_block(self):
        base = input_value()
        account = base.account._replace(endpoint_host="api.alpaca.markets")
        data = base.data_health._replace(gaps_open=1)
        state = base.broker_state._replace(
            unresolved_submission_count=1, local_position_count=1,
            broker_position_count=1,
        )
        report = preflight.evaluate_preflight(input_value(
            credentials_present=False, account=account, data_health=data,
            broker_state=state,
        ), NOW)
        self.assertEqual(report.status, preflight.PreflightStatus.NOT_READY)
        for reason in ("CREDENTIALS_MISSING", "NOT_PAPER_ENDPOINT", "DATA_GAPS_OPEN",
                       "SUBMISSION_UNKNOWN_EXISTS", "POSITION_ALREADY_OPEN"):
            self.assertIn(reason, report.reasons)

    def test_stale_snapshots_and_tamper_fail(self):
        old = NOW - datetime.timedelta(minutes=10)
        report = preflight.evaluate_preflight(input_value(
            account=input_value().account._replace(captured_at=old),
        ), NOW)
        self.assertIn("ACCOUNT_SNAPSHOT_STALE", report.reasons)
        ready = preflight.evaluate_preflight(input_value(), NOW)
        with self.assertRaises(preflight.PreflightError):
            preflight.validate_report(ready._replace(status=preflight.PreflightStatus.NOT_READY))


if __name__ == "__main__":
    unittest.main()
