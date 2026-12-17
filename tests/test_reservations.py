import datetime
import multiprocessing
import sqlite3
import tempfile
import threading
import unittest

from _load import load
from reservation_store_contract import ReservationStoreContractMixin


reserve = load("trader-risk", "reservations")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 10, 19, 14, 15, tzinfo=UTC)


def portfolio(**over):
    positions = over.pop("positions", ())
    open_orders = over.pop("open_orders", ())
    values = {
        "schema_version": reserve.PORTFOLIO_SCHEMA,
        "snapshot_id": "portfolio-001",
        "account_id": "research-account",
        "as_of": NOW,
        "reconciled": True,
        "cash": 1000.0,
        "daily_loss": 20.0,
        "daily_risk_limit": 100.0,
        "positions": tuple(positions),
        "open_orders": tuple(open_orders),
        "positions_hash": reserve.collection_hash(positions),
        "open_orders_hash": reserve.collection_hash(open_orders),
        "reserved_cash": sum(order.reserved_cash for order in open_orders),
        "reserved_risk": sum(order.reserved_risk for order in open_orders),
    }
    values.update(over)
    return reserve.PortfolioSnapshot(**values)


def request(name="r1", risk=40.0, cash=100.0, **over):
    values = {
        "schema_version": reserve.RESERVATION_SCHEMA,
        "reservation_id": name,
        "mode": reserve.RESEARCH_ONLY,
        "portfolio_snapshot_id": "portfolio-001",
        "decision_hash": "decision-" + name,
        "decision_verdict": "PASS_RESEARCH",
        "order_intent_hash": "order-" + name,
        "risk_amount": risk,
        "cash_amount": cash,
        "issued_at": NOW,
        "expires_at": NOW + datetime.timedelta(seconds=60),
    }
    values.update(over)
    at = values["issued_at"]
    gw = reserve.gateway
    snapshot = gw.RiskSnapshot(
        gw.SCHEMA_VERSION, values["portfolio_snapshot_id"], gw.RESEARCH_ONLY,
        at, "TEST", "LONG", 10, 9.5, 11,
        gw.QuoteSnapshot("TEST", 9.99, 10, at, at, "fixture"), True, True, True)
    item = reserve.ReservationRequest(**values, snapshot=snapshot)
    return item._replace(decision_hash=reserve.decision_digest(item))


def sqlite_reserve_worker(database_path, request_name, start_event, result_queue):
    """Independent-process writer used by the SQLite isolation test."""
    try:
        store = reserve.SQLiteReservationStore(database_path)
        if not start_event.wait(10):
            result_queue.put(("ERROR", "start timeout"))
            return
        result = store.reserve(portfolio(), request(request_name, risk=60), NOW)
        result_queue.put((result.outcome.value, result.reason.value))
    except Exception as exc:  # pragma: no cover - returned for parent assertion
        result_queue.put(("ERROR", type(exc).__name__))


class AtomicReservation(unittest.TestCase):
    def test_text_forged_hash_recomputed_block_and_stale_gateway_are_refused(self):
        item = request()
        halted = item._replace(snapshot=item.snapshot._replace(kill_switch=True))
        for bad in (item._replace(snapshot=None), item._replace(decision_hash="x"),
                    item._replace(cash_amount=1), item._replace(order_intent_hash="other"),
                    halted._replace(decision_hash=reserve.decision_digest(halted))):
            book = reserve.ReservationBook()
            self.assertEqual(book.reserve(portfolio(), bad, NOW).reason, reserve.Reason.DECISION_NOT_PASS)
            self.assertFalse(book.events())
        book = reserve.ReservationBook()
        book.reserve(portfolio(), item, NOW)
        deadline = NOW + datetime.timedelta(seconds=10)
        self.assertEqual(book.issue_authorization("r1", "a", "n", deadline).outcome, reserve.Outcome.BLOCK)
        self.assertEqual(reserve.ReservationBook().reserve(portfolio(), item, deadline).outcome, reserve.Outcome.BLOCK)

    def test_models_are_immutable(self):
        snap = portfolio()
        with self.assertRaises(AttributeError):
            snap.cash = 0
        with self.assertRaises(AttributeError):
            request().risk_amount = 0

    def test_reservation_is_idempotent_and_conflicts_fail_closed(self):
        book = reserve.ReservationBook()
        first = book.reserve(portfolio(), request(), NOW)
        again = book.reserve(portfolio(), request(), NOW)
        conflict = book.reserve(portfolio(), request(order_intent_hash="mutated"), NOW)
        self.assertEqual((first.outcome, first.active_risk), (reserve.Outcome.RESERVED_RESEARCH, 40.0))
        self.assertEqual((again.outcome, again.active_risk), (reserve.Outcome.IDEMPOTENT, 40.0))
        self.assertEqual((conflict.outcome, conflict.reason),
                         (reserve.Outcome.BLOCK, reserve.Reason.IDEMPOTENCY_CONFLICT))
        self.assertEqual([event.event_type for event in book.events()], ["reservation.created"])

    def test_two_concurrent_requests_cannot_spend_the_same_risk_budget(self):
        book = reserve.ReservationBook()
        barrier = threading.Barrier(3)
        results = []

        def worker(item):
            barrier.wait()
            results.append(book.reserve(portfolio(), item, NOW))

        threads = [threading.Thread(target=worker, args=(request("r%d" % i, risk=60),))
                   for i in (1, 2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join()

        self.assertEqual(sorted(result.outcome.value for result in results),
                         [reserve.Outcome.NO_TRADE.value, reserve.Outcome.RESERVED_RESEARCH.value])
        self.assertTrue(all(result.active_risk == 60.0 for result in results))
        self.assertEqual(len(book.events()), 1)

    def test_cash_and_daily_risk_are_reserved_atomically(self):
        book = reserve.ReservationBook()
        self.assertEqual(book.reserve(portfolio(), request("r1", risk=30, cash=800), NOW).outcome,
                         reserve.Outcome.RESERVED_RESEARCH)
        cash = book.reserve(portfolio(), request("r2", risk=10, cash=201), NOW)
        risk = book.reserve(portfolio(), request("r3", risk=51, cash=1), NOW)
        self.assertEqual((cash.outcome, cash.reason), (reserve.Outcome.NO_TRADE, reserve.Reason.CASH_LIMIT))
        self.assertEqual((risk.outcome, risk.reason), (reserve.Outcome.NO_TRADE, reserve.Reason.RISK_LIMIT))

    def test_existing_open_orders_consume_cash_and_risk_capacity(self):
        open_order = reserve.OpenOrderSnapshot("o1", "AAPL", "BUY", 2, 200, 30, "OPEN")
        snap = portfolio(open_orders=(open_order,))
        book = reserve.ReservationBook()
        accepted = book.reserve(snap, request("r1", risk=40, cash=700), NOW)
        blocked_risk = book.reserve(snap, request("r2", risk=11, cash=1), NOW)
        blocked_cash = book.reserve(snap, request("r3", risk=1, cash=101), NOW)
        self.assertEqual(accepted.outcome, reserve.Outcome.RESERVED_RESEARCH)
        self.assertEqual(blocked_risk.reason, reserve.Reason.RISK_LIMIT)
        self.assertEqual(blocked_cash.reason, reserve.Reason.CASH_LIMIT)

    def test_expiry_and_release_return_capacity(self):
        book = reserve.ReservationBook()
        short = request("r1", risk=80, expires_at=NOW + datetime.timedelta(seconds=1))
        self.assertEqual(book.reserve(portfolio(daily_loss=0), short, NOW).active_risk, 80)
        later = NOW + datetime.timedelta(seconds=2)
        second = request("r2", risk=80, issued_at=later,
                         expires_at=later + datetime.timedelta(seconds=30))
        result = book.reserve(portfolio(as_of=later, daily_loss=0), second, later)
        self.assertEqual((result.outcome, result.active_risk), (reserve.Outcome.RESERVED_RESEARCH, 80))
        released = book.release("r2", later)
        self.assertEqual((released.outcome, released.active_risk), (reserve.Outcome.RELEASED, 0))
        self.assertEqual([event.sequence for event in book.events()], list(range(1, len(book.events()) + 1)))


class ReconciliationAndAuthorization(unittest.TestCase):
    def test_unreconciled_stale_mismatched_and_nonresearch_inputs_block(self):
        cases = (
            (portfolio(reconciled=False), request(), reserve.Reason.PORTFOLIO_UNRECONCILED),
            (portfolio(as_of=NOW - datetime.timedelta(seconds=31)), request(), reserve.Reason.PORTFOLIO_STALE),
            (portfolio(), request(portfolio_snapshot_id="other"), reserve.Reason.PORTFOLIO_MISMATCH),
            (portfolio(), request(mode="PAPER"), reserve.Reason.MODE_NOT_ALLOWED),
            (portfolio(), request(decision_verdict="NO_TRADE"), reserve.Reason.DECISION_NOT_PASS),
        )
        for snap, item, reason in cases:
            with self.subTest(reason=reason):
                result = reserve.ReservationBook().reserve(snap, item, NOW)
                self.assertEqual((result.outcome, result.reason), (reserve.Outcome.BLOCK, reason))

    def test_hash_mismatch_duplicate_positions_and_bad_reservation_totals_block(self):
        position = reserve.PositionSnapshot("AAPL", 2, 400, 20)
        order = reserve.OpenOrderSnapshot("o1", "MSFT", "BUY", 1, 100, 10, "OPEN")
        good = portfolio(positions=(position,), open_orders=(order,))
        cases = (
            (good._replace(positions_hash="tampered"), reserve.Reason.PORTFOLIO_HASH_MISMATCH),
            (portfolio(positions=(position, position)), reserve.Reason.PORTFOLIO_INCONSISTENT),
            (good._replace(reserved_risk=11), reserve.Reason.PORTFOLIO_INCONSISTENT),
        )
        for snap, reason in cases:
            with self.subTest(reason=reason):
                result = reserve.ReservationBook().reserve(snap, request(), NOW)
                self.assertEqual((result.outcome, result.reason), (reserve.Outcome.BLOCK, reason))

    def test_authorization_is_bound_to_intent_and_consumed_once(self):
        book = reserve.ReservationBook()
        book.reserve(portfolio(), request(), NOW)
        issued = book.issue_authorization("r1", "a1", "nonce-1", NOW)
        token = issued.authorization
        self.assertEqual(issued.outcome, reserve.Outcome.AUTHORIZED_RESEARCH)
        self.assertEqual(token.mode, reserve.RESEARCH_ONLY)

        mutated = token._replace(order_intent_hash="mutated")
        mismatch = book.consume_authorization(mutated, "mutated", NOW)
        self.assertEqual(mismatch.reason, reserve.Reason.AUTHORIZATION_MISMATCH)
        consumed = book.consume_authorization(token, "order-r1", NOW)
        replay = book.consume_authorization(token, "order-r1", NOW)
        self.assertEqual(consumed.outcome, reserve.Outcome.CONSUMED_RESEARCH)
        self.assertEqual((replay.outcome, replay.reason),
                         (reserve.Outcome.BLOCK, reserve.Reason.AUTHORIZATION_REPLAY))
        self.assertEqual([event.event_type for event in book.events()],
                         ["reservation.created", "authorization.issued", "authorization.consumed"])

    def test_authorization_expiry_and_duplicate_issue_fail_closed(self):
        book = reserve.ReservationBook()
        book.reserve(portfolio(), request(), NOW)
        issued = book.issue_authorization("r1", "a1", "nonce-1", NOW, ttl_seconds=1)
        conflict = book.issue_authorization("r1", "a2", "nonce-2", NOW)
        expired = book.consume_authorization(
            issued.authorization, "order-r1", NOW + datetime.timedelta(seconds=2),
        )
        self.assertEqual(conflict.reason, reserve.Reason.AUTHORIZATION_CONFLICT)
        self.assertEqual((expired.outcome, expired.reason),
                         (reserve.Outcome.BLOCK, reserve.Reason.AUTHORIZATION_EXPIRED))


class LedgerRecovery(unittest.TestCase):
    def test_book_satisfies_backend_protocol_and_event_chain_verifies(self):
        book = reserve.ReservationBook()
        self.assertIsInstance(book, reserve.ReservationStore)
        book.reserve(portfolio(), request(), NOW)
        book.issue_authorization("r1", "a1", "nonce-1", NOW)
        self.assertTrue(reserve.verify_event_chain(book.events(), book.head_hash()))
        self.assertEqual(book.events()[0].previous_hash, reserve.ZERO_HASH)
        self.assertEqual(book.events()[0].event_hash, book.events()[1].previous_hash)

    def test_rebuild_preserves_one_use_state_across_a_simulated_crash(self):
        book = reserve.ReservationBook()
        book.reserve(portfolio(), request(), NOW)
        token = book.issue_authorization("r1", "a1", "nonce-1", NOW).authorization

        rebuilt = reserve.ReservationBook.rebuild(book.events(), book.head_hash())
        consumed = rebuilt.consume_authorization(token, "order-r1", NOW)
        self.assertEqual(consumed.outcome, reserve.Outcome.CONSUMED_RESEARCH)
        self.assertEqual((consumed.active_risk, consumed.active_cash), (40.0, 100.0))

        restarted = reserve.ReservationBook.rebuild(rebuilt.events(), rebuilt.head_hash())
        replay = restarted.consume_authorization(token, "order-r1", NOW)
        self.assertEqual((replay.outcome, replay.reason),
                         (reserve.Outcome.BLOCK, reserve.Reason.AUTHORIZATION_REPLAY))
        self.assertTrue(reserve.verify_event_chain(restarted.events()))

    def test_tampered_or_reordered_events_are_rejected(self):
        book = reserve.ReservationBook()
        book.reserve(portfolio(), request(), NOW)
        book.issue_authorization("r1", "a1", "nonce-1", NOW)
        events = book.events()
        tampered = (events[0]._replace(payload_hash="f" * 64),) + events[1:]
        with self.assertRaises(reserve.LedgerIntegrityError):
            reserve.ReservationBook.rebuild(tampered)
        with self.assertRaises(reserve.LedgerIntegrityError):
            reserve.ReservationBook.rebuild(tuple(reversed(events)))
        with self.assertRaises(reserve.LedgerIntegrityError):
            reserve.ReservationBook.rebuild(events[:-1], book.head_hash())


class InMemoryReservationStoreContract(ReservationStoreContractMixin, unittest.TestCase):
    """Reference backend must pass the same contract as future adapters."""

    reserve_module = reserve
    now = NOW
    build_portfolio = staticmethod(portfolio)
    build_request = staticmethod(request)

    def make_store(self):
        return reserve.ReservationBook()


class SQLiteReservationStoreContract(ReservationStoreContractMixin, unittest.TestCase):
    """The local durable backend runs the shared contract against a real DB."""

    reserve_module = reserve
    now = NOW
    build_portfolio = staticmethod(portfolio)
    build_request = staticmethod(request)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database_path = self.directory.name + "/qie-reservations.sqlite"

    def tearDown(self):
        self.directory.cleanup()

    def make_store(self):
        return reserve.SQLiteReservationStore(self.database_path)

    def restart_store(self, store):
        store.close()
        return reserve.SQLiteReservationStore(self.database_path)

    def test_sqlite_store_uses_wal_and_satisfies_protocol(self):
        store = self.make_store()
        self.assertIsInstance(store, reserve.ReservationStore)
        connection = sqlite3.connect(self.database_path)
        try:
            mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(mode.lower(), "wal")
        self.assertTrue(store.integrity_check())

    def test_independent_store_instances_serialize_capacity(self):
        first_store = self.make_store()
        second_store = reserve.SQLiteReservationStore(self.database_path)
        barrier = threading.Barrier(3)
        results = []

        def reserve_once(store, item):
            barrier.wait()
            results.append(store.reserve(portfolio(), item, NOW))

        threads = [
            threading.Thread(target=reserve_once, args=(first_store, request("db-1", risk=60))),
            threading.Thread(target=reserve_once, args=(second_store, request("db-2", risk=60))),
        ]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join()

        self.assertEqual(
            sorted(result.outcome.value for result in results),
            [reserve.Outcome.NO_TRADE.value, reserve.Outcome.RESERVED_RESEARCH.value],
        )
        self.assertTrue(first_store.integrity_check())

    def test_persisted_event_tampering_fails_closed(self):
        store = self.make_store()
        store.reserve(portfolio(), request(), NOW)
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                "UPDATE reservation_events SET payload_hash=? WHERE sequence=1",
                ("f" * 64,),
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaises(reserve.LedgerIntegrityError):
            store.events()

    def test_write_lock_timeout_fails_without_partial_event(self):
        store = reserve.SQLiteReservationStore(self.database_path, timeout_seconds=0.05)
        blocker = sqlite3.connect(self.database_path, isolation_level=None)
        try:
            blocker.execute("BEGIN IMMEDIATE")
            with self.assertRaises(reserve.StorageUnavailableError):
                store.reserve(portfolio(), request(), NOW)
            blocker.execute("ROLLBACK")
        finally:
            if blocker.in_transaction:
                blocker.execute("ROLLBACK")
            blocker.close()
        self.assertEqual(store.events(), ())
        self.assertTrue(store.integrity_check())

    def test_independent_processes_cannot_double_reserve_capacity(self):
        self.make_store()
        context = multiprocessing.get_context("spawn")
        start_event = context.Event()
        result_queue = context.Queue()
        processes = [
            context.Process(
                target=sqlite_reserve_worker,
                args=(self.database_path, "process-%d" % index, start_event, result_queue),
            )
            for index in (1, 2)
        ]
        for process in processes:
            process.start()
        start_event.set()
        results = [result_queue.get(timeout=15) for unused in processes]
        for process in processes:
            process.join(15)
            self.assertEqual(process.exitcode, 0)
        result_queue.close()
        result_queue.join_thread()

        self.assertEqual(
            sorted(outcome for outcome, unused_reason in results),
            [reserve.Outcome.NO_TRADE.value, reserve.Outcome.RESERVED_RESEARCH.value],
        )
        self.assertTrue(reserve.SQLiteReservationStore(self.database_path).integrity_check())

    def test_backup_restore_preserves_consumed_authorization_replay_state(self):
        store = self.make_store()
        store.reserve(portfolio(), request(), NOW)
        token = store.issue_authorization("r1", "backup-auth", "backup-nonce", NOW).authorization
        consumed = store.consume_authorization(token, "order-r1", NOW)
        self.assertEqual(consumed.outcome, reserve.Outcome.CONSUMED_RESEARCH)

        backup = store.create_backup(self.directory.name + "/backups")
        self.assertTrue(reserve.SQLiteReservationStore.verify_backup(
            backup["database_path"], backup["manifest_path"],
        ))
        restored_path = self.directory.name + "/restored/qie.sqlite"
        restored_info = reserve.SQLiteReservationStore.restore_backup(
            backup["database_path"], backup["manifest_path"], restored_path,
        )
        restored = reserve.SQLiteReservationStore(restored_path)
        replay = restored.consume_authorization(token, "order-r1", NOW)
        self.assertEqual(
            (replay.outcome, replay.reason),
            (reserve.Outcome.BLOCK, reserve.Reason.AUTHORIZATION_REPLAY),
        )
        self.assertEqual(restored_info["head_hash"], store.head_hash())
        self.assertEqual(restored_info["event_count"], len(store.events()))

    def test_backup_hash_tampering_and_migration_drift_fail_closed(self):
        store = self.make_store()
        store.reserve(portfolio(), request(), NOW)
        backup = store.create_backup(self.directory.name + "/backups")
        with open(backup["database_path"], "ab") as output:
            output.write(b"tamper")
        with self.assertRaises(reserve.LedgerIntegrityError):
            reserve.SQLiteReservationStore.verify_backup(
                backup["database_path"], backup["manifest_path"],
            )

        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                "UPDATE reservation_migrations SET checksum='invalid' WHERE version=1"
            )
            connection.commit()
        finally:
            connection.close()
        with self.assertRaises(reserve.LedgerIntegrityError):
            reserve.SQLiteReservationStore(self.database_path)

    def test_restore_refuses_to_replace_an_existing_database(self):
        store = self.make_store()
        backup = store.create_backup(self.directory.name + "/backups")
        with self.assertRaises(FileExistsError):
            reserve.SQLiteReservationStore.restore_backup(
                backup["database_path"], backup["manifest_path"], self.database_path,
            )


if __name__ == "__main__":
    unittest.main()
