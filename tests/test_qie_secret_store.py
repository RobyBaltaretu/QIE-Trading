import json
import os
import tempfile
import unittest

from _load import load


store = load("qie-paper", "secret_store")
config = load("qie-paper", "config")


class SecretStoreTests(unittest.TestCase):
    def test_round_trip_is_encrypted_and_credentials_are_redacted(self):
        protect = lambda data: b"ENC:" + data[::-1]
        unprotect = lambda data: data[4:][::-1]
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "paper.dpapi")
            store.save(path, "paper-id", "paper-secret", protect=protect)
            with open(path, "rb") as source:
                raw = source.read()
            self.assertNotIn(b"paper-secret", raw)
            credentials = store.load(path, config.Credentials, unprotect=unprotect)
            self.assertEqual(repr(credentials), "Credentials(<redacted>)")
            self.assertEqual(credentials.headers()["APCA-API-KEY-ID"], "paper-id")
            self.assertTrue(store.delete(path))
            self.assertFalse(store.delete(path))

    def test_wrong_schema_and_empty_values_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "paper.dpapi")
            with self.assertRaises(store.SecretStoreError):
                store.save(path, "", "secret", protect=lambda data: data)
            with open(path, "wb") as output:
                output.write(json.dumps({"schema_version": "wrong"}).encode())
            with self.assertRaises(store.SecretStoreError):
                store.load(path, config.Credentials, unprotect=lambda data: data)

    def test_environment_import_never_needs_secret_on_command_line(self):
        protect = lambda data: b"ENC:" + data[::-1]
        unprotect = lambda data: data[4:][::-1]
        environment = {"ALPACA_API_KEY_ID": "paper-id",
                       "ALPACA_API_SECRET_KEY": "paper-secret"}
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, "paper.dpapi")
            store.save_from_environment(path, environment, protect=protect)
            credentials = store.load(path, config.Credentials, unprotect=unprotect)
            self.assertEqual(credentials.headers()["APCA-API-KEY-ID"], "paper-id")
            with self.assertRaises(store.SecretStoreError):
                store.save_from_environment(path, {}, protect=protect)


if __name__ == "__main__":
    unittest.main()
