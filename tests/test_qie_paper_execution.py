import datetime
import json
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


execution = load("qie-paper", "execution")
client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")
oms = load("qie-paper", "oms")
preflight = load("qie-paper", "preflight")
brackets = load("qie-paper", "bracket_reconciliation")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


def release():
    return oms.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", "a" * 64,
        "ORB_LONG_V1", "TEST", "LONG", NOW,
        NOW + datetime.timedelta(minutes=5), "40", "39.4", "41.2", "1",
        80, 4000, "b" * 64, "c" * 64, "reservation", "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
    )


def permit(item):
    return oms.create_owner_permit(
        item,
        "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW, PERMIT_KEY,
    )


def report(item):
    return preflight.attest(
        preflight.PreflightInput(
            item.recommendation_hash, "READY_FOR_OWNER_PAPER_APPROVAL", "TEST",
            item.expires_at, "40", True, True,
            preflight.AccountSnapshot(
                "paper-api.alpaca.markets", "ACTIVE", False, False, False,
                "100000", NOW, "1" * 64,
            ),
            preflight.AssetSnapshot(
                "TEST", True, True, True, "us_equity", NOW, "2" * 64,
            ),
            preflight.ClockSnapshot(
                True, NOW, NOW + datetime.timedelta(hours=1), "3" * 64,
            ),
            preflight.DataHealth("IEX", True, 0, NOW, 5, "4" * 64),
            preflight.LocalBrokerState(0, 0, 0, 0, True, False), quantity=item.quantity,
        ), NOW, False, item, tuple(ch * 64 for ch in "12345"), PERMIT_KEY)


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = oms.connect(os.path.join(self.temp.name, "oms.sqlite3"))
        self.config = config.DEFAULT_CONFIG._replace(mode="PAPER", network_enabled=True, owner_paper_authorized=True)
        self.credentials = config.Credentials("id", "secret")
        self.reservation_validator = lambda release, intent, now: True
        self.risk_validator = lambda now: True

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def test_successful_submit_is_acknowledged_once(self):
        item = release()
        def sender(method, url, headers, body, timeout):
            payload = json.loads(body)
            return client.HttpResponse(200, json.dumps({
                "id": "broker-1", "status": "new",
                "client_order_id": payload["client_order_id"],
            }).encode(), {})
        state = execution.submit_once(
            item, permit(item), report(item), self.config, self.credentials,
            oms, client, preflight, self.reservation_validator,
            self.risk_validator,
            self.connection, sender, NOW, PERMIT_KEY,
        )
        self.assertEqual(state.status, oms.IntentStatus.ACKNOWLEDGED)
        with self.assertRaises(oms.OmsError):
            execution.submit_once(
                item, permit(item), report(item), self.config, self.credentials,
                oms, client, preflight, self.reservation_validator,
                self.risk_validator,
                self.connection, sender, NOW, PERMIT_KEY,
            )

    def test_timeout_enters_unknown_and_reconciles_without_resubmit(self):
        item = release()
        def timeout(*unused):
            raise TimeoutError("timeout")
        state = execution.submit_once(
            item, permit(item), report(item), self.config, self.credentials,
            oms, client, preflight, self.reservation_validator,
            self.risk_validator,
            self.connection, timeout, NOW, PERMIT_KEY,
        )
        self.assertEqual(state.status, oms.IntentStatus.SUBMISSION_UNKNOWN)
        calls = []
        def lookup(method, url, headers, body, timeout_seconds):
            calls.append((method, url))
            return client.HttpResponse(200, json.dumps({
                "id": "broker-1", "status": "new",
                "client_order_id": state.intent.client_order_id,
            }).encode(), {})
        reconciled = execution.reconcile_unknown(
            state.intent.intent_id, self.config, self.credentials,
            oms, client, self.connection, lookup, NOW,
        )
        self.assertEqual(reconciled.status, oms.IntentStatus.ACKNOWLEDGED)
        self.assertEqual(calls[0][0], "GET")

    def test_definitive_4xx_is_rejected_not_unknown(self):
        item = release()
        def rejected(*unused):
            return client.HttpResponse(422, b'{"code":42210000}', {})
        state = execution.submit_once(
            item, permit(item), report(item), self.config, self.credentials,
            oms, client, preflight, self.reservation_validator,
            self.risk_validator,
            self.connection, rejected, NOW, PERMIT_KEY,
        )
        self.assertEqual(state.status, oms.IntentStatus.REJECTED)

    def test_invalid_mac_precedes_reservation_and_oms(self):
        item = release()
        with self.assertRaisesRegex(execution.ExecutionError, "integrity"):
            execution.submit_once(
                item, permit(item), report(item)._replace(signature="0" * 64),
                self.config, self.credentials, oms, client, preflight,
                self.fail, self.fail, self.connection, self.fail, NOW, PERMIT_KEY)
        self.assertFalse(oms.list_states(self.connection))

    def test_not_ready_or_mismatched_preflight_blocks_before_registration(self):
        item = release()
        not_ready = report(item)._replace(status=preflight.PreflightStatus.NOT_READY)
        with self.assertRaises(execution.ExecutionError):
            execution.submit_once(
                item, permit(item), not_ready, self.config, self.credentials,
                oms, client, preflight, self.reservation_validator,
                self.risk_validator,
                self.connection, lambda *args: None, NOW, PERMIT_KEY,
            )

    def test_missing_reservation_blocks_before_oms_registration(self):
        item = release()
        with self.assertRaises(execution.ExecutionError):
            execution.submit_once(
                item, permit(item), report(item), self.config, self.credentials,
                oms, client, preflight, lambda release, intent, now: False,
                self.risk_validator,
                self.connection, lambda *args: None, NOW, PERMIT_KEY,
            )

    def test_loss_ledger_blocks_before_reservation_and_oms(self):
        item = release()
        with self.assertRaises(execution.ExecutionError):
            execution.submit_once(
                item, permit(item), report(item), self.config, self.credentials,
                oms, client, preflight, self.reservation_validator,
                lambda now: False,
                self.connection, lambda *args: None, NOW, PERMIT_KEY,
            )

    def test_acknowledged_entry_requires_exact_nested_bracket_reconciliation(self):
        item = release()
        def sender(method, url, headers, body, timeout):
            payload = json.loads(body)
            return client.HttpResponse(200, json.dumps({
                "id": "broker-entry-1", "status": "new",
                "client_order_id": payload["client_order_id"],
            }).encode(), {})
        state = execution.submit_once(
            item, permit(item), report(item), self.config, self.credentials,
            oms, client, preflight, self.reservation_validator,
            self.risk_validator, self.connection, sender, NOW, PERMIT_KEY,
        )
        def nested(method, url, headers, body, timeout):
            self.assertTrue(url.endswith("/broker-entry-1?nested=true"))
            legs = [
                {"id": "broker-target-1", "client_order_id": "alpaca-target",
                 "symbol": "TEST", "side": "sell", "qty": "1",
                 "filled_qty": "0", "filled_avg_price": None, "status": "held",
                 "group_id": "group-1", "group_role": "take_profit",
                 "limit_price": "41.2", "stop_price": None},
                {"id": "broker-stop-1", "client_order_id": "alpaca-stop",
                 "symbol": "TEST", "side": "sell", "qty": "1",
                 "filled_qty": "0", "filled_avg_price": None, "status": "held",
                 "group_id": "group-1", "group_role": "stop_loss",
                 "limit_price": None, "stop_price": "39.4"},
            ]
            payload = {"id": "broker-entry-1", "client_order_id": state.intent.client_order_id,
                       "status": "new",
                       "symbol": "TEST", "side": "buy", "order_class": "bracket",
                       "group_id": "group-1", "group_role": "entry", "legs": legs}
            return client.HttpResponse(200, json.dumps(payload).encode(), {})
        reconciled = execution.reconcile_bracket(
            state.intent.intent_id, self.config, self.credentials, oms, client,
            brackets, self.connection, nested, NOW,
        )
        self.assertEqual(reconciled.group_id, "group-1")
        self.assertEqual(reconciled.bracket_status, "ENTRY_PENDING")

    def test_only_exact_unfilled_qie_entry_can_be_canceled(self):
        item = release()
        def submit(method, url, headers, body, timeout):
            payload = json.loads(body)
            return client.HttpResponse(200, json.dumps({
                "id": "broker-cancel-1", "status": "new",
                "client_order_id": payload["client_order_id"],
            }).encode(), {})
        state = execution.submit_once(
            item, permit(item), report(item), self.config, self.credentials,
            oms, client, preflight, self.reservation_validator,
            self.risk_validator, self.connection, submit, NOW, PERMIT_KEY,
        )
        def cancel(method, url, unused_headers, body, unused_timeout):
            self.assertEqual(method, "DELETE")
            self.assertTrue(url.endswith("/v2/orders/broker-cancel-1"))
            self.assertIsNone(body)
            return client.HttpResponse(204, b"", {})
        pending = execution.cancel_unfilled_entry(
            state.intent.intent_id, self.config, self.credentials, oms, client,
            self.connection, cancel, NOW,
        )
        self.assertEqual(pending.status, oms.IntentStatus.PENDING_CANCEL)
        with self.assertRaises(execution.ExecutionError):
            execution.cancel_unfilled_entry(
                state.intent.intent_id, self.config, self.credentials, oms, client,
                self.connection, cancel, NOW,
            )

        def canceled_get(method, url, unused_headers, body, unused_timeout):
            self.assertEqual(method, "GET")
            self.assertTrue(url.startswith("https://paper-api.alpaca.markets/v2/orders/broker-cancel-1"))
            return client.HttpResponse(200, json.dumps({
                "id": "broker-cancel-1", "status": "canceled", "filled_qty": "0",
                "client_order_id": state.intent.client_order_id,
            }).encode(), {})
        confirmed = execution.confirm_entry_cancel(
            state.intent.intent_id, self.config, self.credentials, oms, client,
            self.connection, canceled_get, NOW,
        )
        self.assertEqual(confirmed.status, oms.IntentStatus.CANCELED)

    def test_fill_during_pending_cancel_remains_visible(self):
        item = release()
        def submit(method, url, headers, body, timeout):
            payload = json.loads(body)
            return client.HttpResponse(200, json.dumps({
                "id": "broker-race-1", "status": "new",
                "client_order_id": payload["client_order_id"],
            }).encode(), {})
        state = execution.submit_once(
            item, permit(item), report(item), self.config, self.credentials,
            oms, client, preflight, self.reservation_validator,
            self.risk_validator, self.connection, submit, NOW, PERMIT_KEY,
        )
        pending = execution.cancel_unfilled_entry(
            state.intent.intent_id, self.config, self.credentials, oms, client,
            self.connection, lambda *args: client.HttpResponse(204, b"", {}), NOW,
        )
        self.assertEqual(pending.status, oms.IntentStatus.PENDING_CANCEL)
        oms.record_fill(self.connection, state.intent.intent_id,
                        "race-execution-1", "1", "40.01", NOW)
        filled = oms.get_state(self.connection, state.intent.intent_id)
        self.assertEqual(filled.status, oms.IntentStatus.FILLED)
        self.assertEqual(filled.filled_quantity, "1")
        self.assertEqual(filled.average_fill_price, "40.01")


if __name__ == "__main__":
    unittest.main()
