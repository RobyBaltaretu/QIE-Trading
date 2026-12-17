import datetime
import os
import tempfile
import unittest

from _load import load, PERMIT_KEY


reservations = load("qie-paper", "reservations")
oms = load("qie-paper", "oms")
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=datetime.timezone.utc)


def release(reservation_id):
    return oms.RecommendationRelease(
        "qie.recommendation-release.v1", "rec", "a" * 64,
        "ORB_LONG_V1", "TEST", "LONG", NOW,
        NOW + datetime.timedelta(minutes=5), "40", "39.4", "41.2", "1",
        80, 4000, "b" * 64, "c" * 64, reservation_id,
        "READY_FOR_OWNER_PAPER_APPROVAL", "1", "d" * 64,
    )


class PaperReservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = reservations.connect(os.path.join(self.temp.name, "risk.sqlite3"))

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def add_small(self, index):
        return reservations.reserve(
            self.connection, "paper-res-" + str(index) * 24, str(index) * 64,
            "c" * 64, 10, 2000, NOW, NOW + datetime.timedelta(minutes=1))

    def test_fifth_position_blocked_even_below_cash_and_risk_limits(self):
        for i in range(1, 5):
            self.add_small(i)
        with self.assertRaisesRegex(reservations.PaperReservationError, "position limit"):
            self.add_small(5)

    def test_damaged_status_cannot_hide_exposure(self):
        rid = self.add_small(1)
        reservations.bind_intent(self.connection, rid, "e" * 64, NOW)
        self.connection.execute("UPDATE paper_risk_reservations SET status='RELEASED'")
        with self.assertRaisesRegex(reservations.PaperReservationError, "integrity"):
            self.add_small(2)

    def test_bind_is_half_open_and_intent_alone_cannot_release(self):
        from types import SimpleNamespace
        rid = self.add_small(1)
        for t in (NOW - datetime.timedelta(seconds=1), NOW + datetime.timedelta(minutes=1)):
            with self.assertRaisesRegex(reservations.PaperReservationError, "bindable"):
                reservations.bind_intent(self.connection, rid, "e" * 64, t)
        reservations.bind_intent(self.connection, rid, "e" * 64, NOW)
        with self.assertRaisesRegex(reservations.PaperReservationError, "settlement"):
            reservations.release(self.connection, rid, closed_intent=SimpleNamespace(
                intent_hash="e" * 64, recommendation_hash="1" * 64))
        self.assertEqual(self.connection.execute(
            "SELECT status FROM paper_risk_reservations").fetchone(), ("BOUND",))

    def test_f16_discriminates_acceptance_and_unrelated_failure(self):
        from unittest.mock import patch
        audit = load("docs/audit/multidisciplinary/scripts", "E04_fault_injection")
        original = audit.reservations.reserve
        for outcome in ("reject", "accept", "error"):
            def reserve(connection, rid, *args):
                if rid.endswith("3" * 24):
                    if outcome == "accept":
                        return rid
                    if outcome == "error":
                        raise audit.reservations.PaperReservationError("unexpected")
                return original(connection, rid, *args)
            with patch.object(audit, "TMP", self.temp.name), patch.object(audit.reservations, "reserve", reserve):
                if outcome == "error":
                    with self.assertRaisesRegex(audit.reservations.PaperReservationError, "unexpected"):
                        audit.f16_reservation_expiry()
                else:
                    audit.f16_reservation_expiry()
                    expected = "REFUTADO" if outcome == "reject" else "DEFECTO"
                    self.assertTrue(audit.RESULTS[-1]["verdict"].startswith(expected))

    def test_reservation_binds_exact_release_and_intent(self):
        reservation_id = reservations.derive_reservation_id("rec", "c" * 64)
        reservation_id = reservations.reserve(
            self.connection, reservation_id, "a" * 64, "c" * 64, 80, 4000,
            NOW, NOW + datetime.timedelta(minutes=5),
        )
        item = release(reservation_id)
        permit = oms.create_owner_permit(
            item.recommendation_hash,
            "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW, PERMIT_KEY,
        )
        intent = oms.build_intent(item, permit, NOW, PERMIT_KEY)
        self.assertTrue(reservations.validate_active(self.connection, item, intent, NOW))
        self.assertTrue(reservations.bind_intent(
            self.connection, reservation_id, intent.intent_hash, NOW,
        ))
        self.assertTrue(reservations.validate_active(self.connection, item, intent, NOW))

    def test_duplicate_aggregate_limit_tamper_and_release_fail_closed(self):
        reservation_id = reservations.derive_reservation_id("rec", "c" * 64)
        first = reservations.reserve(
            self.connection, reservation_id, "a" * 64, "c" * 64, 100, 5000,
            NOW, NOW + datetime.timedelta(minutes=5),
        )
        with self.assertRaises(reservations.PaperReservationError):
            reservations.reserve(
                self.connection, reservation_id, "a" * 64, "c" * 64, 100, 5000,
                NOW, NOW + datetime.timedelta(minutes=5),
            )
        reservations.release(self.connection, first)
        item = release(first)
        permit = oms.create_owner_permit(
            item.recommendation_hash,
            "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW, PERMIT_KEY,
        )
        with self.assertRaises(reservations.PaperReservationError):
            reservations.validate_active(
                self.connection, item, oms.build_intent(item, permit, NOW, PERMIT_KEY), NOW,
            )

    def test_adr_0006_gross_and_symbol_limits_independent_of_risk(self):
        def add(i, amount):
            reservations.reserve(self.connection,
                                 reservations.derive_reservation_id(str(i), "c" * 64),
                                 "%064x" % i, "c" * 64, 10, amount, NOW,
                                 NOW + datetime.timedelta(minutes=5))
        with self.assertRaises(reservations.PaperReservationError):
            add(1, 12501)
        for i in range(1, 4):
            add(i, 12500)
        with self.assertRaises(reservations.PaperReservationError):
            add(4, 2501)
        add(4, 2500)

    def test_revised_individual_and_aggregate_limits_reject_excess(self):
        for index in (1, 2):
            reservations.reserve(
                self.connection,
                reservations.derive_reservation_id("rec-%d" % index, "c" * 64),
                "%064x" % index, "c" * 64, 100, 5_000,
                NOW, NOW + datetime.timedelta(minutes=5),
            )
        with self.assertRaises(reservations.PaperReservationError):
            reservations.reserve(
                self.connection,
                reservations.derive_reservation_id("rec-3", "c" * 64),
                "a" * 64, "c" * 64, 1, 1,
                NOW, NOW + datetime.timedelta(minutes=5),
            )
        with self.assertRaises(reservations.PaperReservationError):
            reservations.reserve(
                self.connection,
                reservations.derive_reservation_id("rec-4", "c" * 64),
                "a" * 64, "c" * 64, 1, 12_501,
                NOW, NOW + datetime.timedelta(minutes=5),
            )

    def test_bound_risk_remains_reserved_after_entry_expiry(self):
        for index in (1, 2):
            at = NOW + datetime.timedelta(minutes=6 * (index - 1))
            reservation_id = reservations.derive_reservation_id(
                "open-%d" % index, "%064x" % index,
            )
            reservations.reserve(
                self.connection, reservation_id, "%064x" % index,
                "%064x" % index, 100, 5000,
                at, at + datetime.timedelta(minutes=5),
            )
            reservations.bind_intent(self.connection, reservation_id, "%064x" % index, at)

        later = NOW + datetime.timedelta(minutes=12)
        with self.assertRaisesRegex(reservations.PaperReservationError, "aggregate"):
            reservations.reserve(
                self.connection,
                reservations.derive_reservation_id("third", "3" * 64),
                "3" * 64, "3" * 64, 1, 100,
                later, later + datetime.timedelta(minutes=5),
            )

    def test_expired_unbound_entry_does_not_consume_open_risk(self):
        reservations.reserve(
            self.connection,
            reservations.derive_reservation_id("expired", "c" * 64),
            "a" * 64, "c" * 64, 100, 5000,
            NOW, NOW + datetime.timedelta(minutes=5),
        )
        later = NOW + datetime.timedelta(minutes=6)
        reservation_id = reservations.derive_reservation_id("new", "d" * 64)
        self.assertEqual(reservations.reserve(
            self.connection, reservation_id, "b" * 64, "d" * 64,
            100, 5000, later, later + datetime.timedelta(minutes=5),
        ), reservation_id)

    def test_owner_nonce_survives_oms_recreation(self):
        reservation_id = reservations.derive_reservation_id("rec", "c" * 64)
        reservations.reserve(self.connection, reservation_id, "a" * 64,
                             "c" * 64, 80, 4000, NOW,
                             NOW + datetime.timedelta(minutes=5))
        item = release(reservation_id)
        permit = oms.create_owner_permit(
            item.recommendation_hash,
            "AUTORIZO PAPER QIE %s" % item.recommendation_hash[:12], NOW,
            PERMIT_KEY,
        )
        intent = oms.build_intent(item, permit, NOW, PERMIT_KEY)
        self.assertTrue(reservations.validate_and_bind(
            self.connection, item, intent, NOW, permit))
        with tempfile.TemporaryDirectory() as temporary:
            oms.connect(os.path.join(temporary, "recreated-oms.sqlite3")).close()
        self.connection.close()
        self.connection = reservations.connect(os.path.join(self.temp.name, "risk.sqlite3"))
        with self.assertRaises(reservations.PaperReservationError):
            reservations.validate_and_bind(
                self.connection, item, intent, NOW, permit)
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM paper_owner_nonces").fetchone()[0], 1)

        other_id = reservations.derive_reservation_id("other", "d" * 64)
        reservations.reserve(self.connection, other_id, "d" * 64, "d" * 64,
                             80, 4000, NOW, NOW + datetime.timedelta(minutes=5))
        with self.assertRaisesRegex(reservations.PaperReservationError, "nonce"):
            reservations.bind_intent(self.connection, other_id, "e" * 64, NOW,
                                     permit.nonce, permit.approval_hash)
        self.assertEqual(reservations.permit_candidate(
            self.connection, "d" * 64, NOW)["reservation_id"], other_id)


if __name__ == "__main__":
    unittest.main()
