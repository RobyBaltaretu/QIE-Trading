import contextlib
import datetime
import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from _load import load


cli = load("qie-paper", "operator_cli")
reservations = load("qie-paper", "reservations")
ledger = load("qie-paper", "risk_ledger")
owner_secret = load("qie-paper", "owner_permit_secret")
oms = load("qie-paper", "oms")


class FakeDpapi:
    @staticmethod
    def _dpapi_protect(value):
        return b"sealed:" + value[::-1]

    @staticmethod
    def _dpapi_unprotect(value):
        if not value.startswith(b"sealed:"):
            raise RuntimeError("invalid blob")
        return value[7:][::-1]


class OwnerPermitCliTests(unittest.TestCase):
    def test_legacy_and_preview_reservations_cannot_issue_permits(self):
        from test_qie_paper_oms import release
        conn = reservations.connect(":memory:")
        self.addCleanup(conn.close)
        for i, status in enumerate(("legacy", "PREVIEW_ONLY", "READY_FOR_OWNER_PAPER_APPROVAL"), 1):
            order = release(reservation_id="paper-res-" + str(i)*24, recommendation_hash=str(i)*64,
                            status=status)
            if i == 3:
                # The prior records are expired for the aggregate check.
                order = order._replace(decision_at=order.expires_at,
                                       expires_at=order.expires_at + datetime.timedelta(minutes=5))
            reservations.reserve(conn, order.reservation_id, order.recommendation_hash,
                                 order.risk_decision_hash, order.risk_minor, order.notional_minor,
                                 order.decision_at, order.expires_at, release=None if i == 1 else order)
            if i == 3:
                conn.execute("UPDATE paper_reserved_releases SET payload='{}'")
            with self.assertRaises(reservations.PaperReservationError):
                reservations.permit_release(conn, order.recommendation_hash, order.decision_at, oms)

    def test_interactive_exact_approval_writes_a_signed_short_lived_permit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = os.path.join(os.path.realpath(temporary), "runtime")
            os.makedirs(root)
            ledger.connect(os.path.join(root, "risk.sqlite3")).close()
            now = datetime.datetime.now(datetime.timezone.utc)
            recommendation_hash = "a" * 64
            risk_hash = "c" * 64
            reservation_id = reservations.derive_reservation_id("cli-test", risk_hash)
            connection = reservations.connect(os.path.join(root, "reservations.sqlite3"))
            try:
                from test_qie_paper_oms import release
                order = release(reservation_id=reservation_id, decision_at=now - datetime.timedelta(seconds=1),
                                expires_at=now + datetime.timedelta(minutes=5))
                reservations.reserve(
                    connection, reservation_id, recommendation_hash, risk_hash,
                    80, 4000, now - datetime.timedelta(seconds=1),
                    now + datetime.timedelta(minutes=5), release=order,
                )
            finally:
                connection.close()
            modules = cli._modules()
            modules["runtime"].default_root = lambda: root
            modules["secret_store"] = FakeDpapi
            phrase = "AUTORIZO PAPER QIE %s" % recommendation_hash[:12]
            with (mock.patch.object(cli, "_modules", return_value=modules),
                  mock.patch.object(cli, "PAPER_POLICY_APPROVED", True),
                  mock.patch.object(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True)),
                  mock.patch.dict(os.environ, {"LOCALAPPDATA": temporary}),
                  mock.patch("builtins.input", return_value=phrase),
                  contextlib.redirect_stdout(io.StringIO())):
                result = cli.main(["--runtime-root", root,
                                   "--secret-path", os.path.join(temporary, "unused.dpapi"),
                                   "owner-permit-issue", "--recommendation-hash",
                                   recommendation_hash])
            self.assertEqual(result, 0)
            files = [name for name in os.listdir(root) if name.startswith("owner-permit-")]
            self.assertEqual(len(files), 1)
            permit = owner_secret.load_permit(
                os.path.join(root, files[0]), FakeDpapi, oms)
            key = owner_secret.load(owner_secret.default_path(
                {"LOCALAPPDATA": temporary}), FakeDpapi)
            self.assertEqual(permit.approval_hash, oms._permit_mac(
                key, order, permit.approved_at,
                permit.expires_at, permit.nonce,
            ))
            self.assertLessEqual((permit.expires_at - permit.approved_at).total_seconds(), 300)
