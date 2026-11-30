"""Reusable conformance checks for QIE reservation-store adapters.

Concrete adapters subclass ``ReservationStoreContractMixin`` together with a
test framework class and provide ``make_store`` and ``restart_store``. The
default restart implementation exercises the in-memory event export/rebuild
path; a durable adapter should override it to close and reopen its real store.
"""

import threading


class ReservationStoreContractMixin:
    """Behavioral contract shared by the reference and durable backends."""

    reserve_module = None
    now = None
    build_portfolio = None
    build_request = None

    def make_store(self):
        raise NotImplementedError

    def restart_store(self, store):
        return self.reserve_module.ReservationBook.rebuild(
            store.events(), store.head_hash(),
        )

    def test_store_contract_idempotency_is_stable(self):
        module = self.reserve_module
        store = self.make_store()
        item = self.build_request()
        first = store.reserve(self.build_portfolio(), item, self.now)
        repeated = store.reserve(self.build_portfolio(), item, self.now)
        conflicting = store.reserve(
            self.build_portfolio(),
            self.build_request(order_intent_hash="conflicting-intent"),
            self.now,
        )
        self.assertEqual(first.outcome, module.Outcome.RESERVED_RESEARCH)
        self.assertEqual(repeated.outcome, module.Outcome.IDEMPOTENT)
        self.assertEqual(conflicting.reason, module.Reason.IDEMPOTENCY_CONFLICT)

    def test_store_contract_capacity_is_atomic_under_contention(self):
        module = self.reserve_module
        store = self.make_store()
        barrier = threading.Barrier(3)
        results = []

        def reserve_once(item):
            barrier.wait()
            results.append(store.reserve(self.build_portfolio(), item, self.now))

        threads = [
            threading.Thread(
                target=reserve_once,
                args=(self.build_request("contract-%d" % index, risk=60),),
            )
            for index in (1, 2)
        ]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join()

        self.assertEqual(
            sorted(result.outcome.value for result in results),
            [module.Outcome.NO_TRADE.value, module.Outcome.RESERVED_RESEARCH.value],
        )

    def test_store_contract_restart_preserves_one_use_authorization(self):
        module = self.reserve_module
        store = self.make_store()
        store.reserve(self.build_portfolio(), self.build_request(), self.now)
        token = store.issue_authorization(
            "r1", "contract-auth", "contract-nonce", self.now,
        ).authorization

        restarted = self.restart_store(store)
        consumed = restarted.consume_authorization(token, "order-r1", self.now)
        self.assertEqual(consumed.outcome, module.Outcome.CONSUMED_RESEARCH)

        restarted_again = self.restart_store(restarted)
        replay = restarted_again.consume_authorization(token, "order-r1", self.now)
        self.assertEqual(
            (replay.outcome, replay.reason),
            (module.Outcome.BLOCK, module.Reason.AUTHORIZATION_REPLAY),
        )

    def test_store_contract_restart_preserves_active_totals_and_chain_head(self):
        module = self.reserve_module
        store = self.make_store()
        store.reserve(
            self.build_portfolio(daily_loss=0),
            self.build_request(risk=30, cash=125),
            self.now,
        )
        trusted_head = store.head_hash()
        restarted = self.restart_store(store)
        result = restarted.reserve(
            self.build_portfolio(daily_loss=0),
            self.build_request("contract-second", risk=10, cash=25),
            self.now,
        )
        self.assertEqual((result.active_risk, result.active_cash), (40.0, 150.0))
        self.assertNotEqual(restarted.head_hash(), trusted_head)
        self.assertTrue(module.verify_event_chain(restarted.events(), restarted.head_hash()))
