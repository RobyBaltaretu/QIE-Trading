import datetime
import json
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


recovery = load("qie-paper", "recovery")
execution = load("qie-paper", "execution")
client = load("qie-paper", "alpaca_client")
config = load("qie-paper", "config")
oms = load("qie-paper", "oms")
brackets = load("qie-paper", "bracket_reconciliation")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class RecoveryTests(unittest.TestCase):
    def test_unknown_submit_recovers_entry_and_nested_protection(self):
        release = oms.RecommendationRelease(
            "qie.recommendation-release.v1", "rec", "a" * 64,
            "ORB_LONG_V1", "TEST", "LONG", NOW,
            NOW + datetime.timedelta(minutes=5), "40", "39.24", "42", "1",
            100, 4000, "b" * 64, "c" * 64, "reservation",
            "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
        )
        permit = oms.create_owner_permit(
            release.recommendation_hash,
            "AUTORIZO PAPER QIE %s" % release.recommendation_hash[:12], NOW, PERMIT_KEY,
        )
        intent = oms.build_intent(release, permit, NOW, PERMIT_KEY)
        with tempfile.TemporaryDirectory() as temporary:
            connection = oms.connect(os.path.join(temporary, "oms.sqlite3"))
            oms.register_intent(connection, intent, NOW)
            oms.mark_submit_started(connection, intent.intent_id, NOW)
            oms.mark_submission_unknown(connection, intent.intent_id, NOW, "TimeoutError")

            def sender(method, url, unused_headers, unused_body, unused_timeout):
                self.assertEqual(method, "GET")
                if "by_client_order_id" in url:
                    payload = {"id": "entry-123", "status": "new",
                               "client_order_id": intent.client_order_id}
                else:
                    legs = [
                        {"id": "target-123", "client_order_id": "target-client",
                         "symbol": "TEST", "side": "sell", "qty": "1",
                         "filled_qty": "0", "filled_avg_price": None,
                         "status": "new", "group_id": "group-123",
                         "group_role": "take_profit", "limit_price": "42",
                         "stop_price": None},
                        {"id": "stop-123", "client_order_id": "stop-client",
                         "symbol": "TEST", "side": "sell", "qty": "1",
                         "filled_qty": "0", "filled_avg_price": None,
                         "status": "new", "group_id": "group-123",
                         "group_role": "stop_loss", "limit_price": None,
                         "stop_price": "39.24"},
                    ]
                    payload = {"id": "entry-123", "status": "filled",
                               "client_order_id": intent.client_order_id,
                               "symbol": "TEST", "side": "buy",
                               "order_class": "bracket", "group_id": "group-123",
                               "group_role": "entry", "legs": legs}
                return client.HttpResponse(200, json.dumps(payload).encode(), {})

            modules = {"oms": oms, "execution": execution,
                       "alpaca_client": client,
                       "bracket_reconciliation": brackets}
            results = recovery.reconcile_all(
                connection, config.research_network_config(True),
                config.Credentials("id", "secret"), sender, NOW, modules,
            )
            self.assertEqual(results[0].after, "FILLED")
            self.assertEqual(results[0].bracket_status, "PROTECTED")
            connection.close()

            # A local cancel (including legacy terminal records) may hide a fill.
            for status in ("pending_cancel", "canceled"):
                path = os.path.join(temporary, status + ".sqlite3")
                connection = oms.connect(path)
                oms.register_intent(connection, intent, NOW)
                oms.mark_submit_started(connection, intent.intent_id, NOW)
                oms.acknowledge(connection, intent.intent_id, "entry-123", "new", NOW)
                oms.reconcile(connection, intent.intent_id, "entry-123", status, NOW)
                connection.close()
                connection = oms.connect(path)
                try:
                    def filled(*args):
                        payload = json.loads(sender(*args).body)
                        payload.update(filled_qty="1", filled_avg_price="39.99")
                        return client.HttpResponse(200, json.dumps(payload).encode(), {})
                    result = recovery.reconcile_all(
                        connection, config.research_network_config(True),
                        config.Credentials("id", "secret"), filled, NOW, modules)
                    self.assertEqual(result[0].bracket_status, "PROTECTED")
                    state = oms.get_state(connection, intent.intent_id)
                    self.assertEqual((state.status.value, state.filled_quantity,
                                      state.average_fill_price), ("FILLED", "1", "39.99"))
                    oms.record_fill(connection, intent.intent_id, "late", "1", "39.99", NOW)
                    self.assertEqual(oms.get_state(connection, intent.intent_id).filled_quantity, "1")
                finally:
                    connection.close()


if __name__ == "__main__":
    unittest.main()
