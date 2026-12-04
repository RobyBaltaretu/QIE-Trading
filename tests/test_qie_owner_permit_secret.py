import os
import tempfile
import unittest

from _load import load


store = load("qie-paper", "owner_permit_secret")


class FakeDpapi:
    @staticmethod
    def _dpapi_protect(value):
        return b"encrypted:" + value[::-1]

    @staticmethod
    def _dpapi_unprotect(value):
        if not value.startswith(b"encrypted:"):
            raise RuntimeError("invalid blob")
        return value[len(b"encrypted:"):][::-1]


class OwnerPermitSecretTests(unittest.TestCase):
    def test_key_is_durable_and_not_plaintext(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "owner-permit.dpapi")
            self.assertTrue(store.ensure(path, FakeDpapi))
            key = store.load(path, FakeDpapi)
            self.assertEqual(len(key), 32)
            with open(path, "rb") as source:
                self.assertNotIn(key, source.read())
            self.assertFalse(store.ensure(path, FakeDpapi))
            self.assertEqual(store.load(path, FakeDpapi), key)

    def test_missing_or_corrupt_key_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "owner-permit.dpapi")
            with self.assertRaises(store.OwnerPermitSecretError):
                store.load(path, FakeDpapi)
            with open(path, "wb") as target:
                target.write(b"bad")
            with self.assertRaises(store.OwnerPermitSecretError):
                store.ensure(path, FakeDpapi)
