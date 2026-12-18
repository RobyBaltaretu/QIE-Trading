import datetime
import unittest

from _load import load


snapshots = load("qie-paper", "snapshots")
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=datetime.timezone.utc)


class SnapshotTests(unittest.TestCase):
    def test_account_asset_clock_and_inventory_parse_strictly(self):
        account = snapshots.parse_account({
            "status": "ACTIVE", "trading_blocked": False,
            "account_blocked": False, "trade_suspended_by_user": False,
            "buying_power": "100000",
        }, NOW, "a" * 64)
        self.assertEqual(account.endpoint_host, "paper-api.alpaca.markets")
        asset = snapshots.parse_asset({
            "symbol": "TEST", "status": "active", "tradable": True,
            "fractionable": True, "class": "us_equity",
        }, NOW, "b" * 64)
        self.assertTrue(asset.tradable)
        clock = snapshots.parse_clock({
            "is_open": True, "timestamp": "2026-12-01T15:00:00Z",
            "next_close": "2026-12-01T21:00:00Z",
        }, NOW, "c" * 64)
        self.assertTrue(clock.is_open)
        with self.assertRaises(snapshots.SnapshotError):
            snapshots.parse_clock({
                "is_open": True, "timestamp": "2026-12-01T14:59:54Z",
                "next_close": "2026-12-01T21:00:00Z",
            }, NOW, "c" * 64)
        inventory = snapshots.parse_inventory([], [{"symbol": "TEST", "qty": "1"}], (("TEST", "1"),))
        self.assertTrue(inventory.positions_match)

    def test_fractionable_is_required_evidence_even_for_whole_shares(self):
        payload = {"symbol": "TEST", "status": "active", "class": "us_equity", "tradable": True}
        for row in (payload, dict(payload, fractionable="false"), dict(payload, fractionable=0)):
            with self.assertRaises(snapshots.SnapshotError):
                snapshots.parse_asset(row, NOW, "b" * 64)
        self.assertIs(snapshots.parse_asset(dict(payload, fractionable=False),
                                            NOW, "b" * 64).fractionable, False)

    def test_inventory_mismatch_and_invalid_payloads_fail_or_flag(self):
        inventory = snapshots.parse_inventory([], [{"symbol": "TEST", "qty": "1"}], ())
        self.assertFalse(inventory.positions_match)
        with self.assertRaises(snapshots.SnapshotError):
            snapshots.parse_account({}, NOW, "a" * 64)
        with self.assertRaises(snapshots.SnapshotError):
            snapshots.parse_inventory([], [{"symbol": "TEST", "qty": "nan"}], ())


if __name__ == "__main__":
    unittest.main()
