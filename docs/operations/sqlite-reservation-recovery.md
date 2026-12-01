# SQLite reservation recovery

## Scope

This procedure applies only to the local QIE research reservation ledger. It
does not authorize paper or live trading. Keep the database and its backups on
a local filesystem, never a network share.

## Backup invariants

`SQLiteReservationStore.create_backup(directory)`:

1. verifies SQLite and the hash-linked event chain;
2. uses SQLite's online backup API for a consistent snapshot;
3. records schema and migration checksums, event count and ledger head;
4. hashes the resulting database with SHA-256;
5. writes a canonical JSON manifest;
6. re-verifies the database and manifest before returning success.

Treat the `.sqlite` file and its `.manifest.json` as one backup unit. A copied
database without its matching manifest is not a certified backup.

## Restore drill

1. Stop or isolate all writers that would use the target deployment.
2. Call `SQLiteReservationStore.verify_backup(database, manifest)`.
3. Select a new, empty target path on a local filesystem.
4. Call `SQLiteReservationStore.restore_backup(database, manifest, target)`.
5. Open the restored store and run `integrity_check()`.
6. Compare event count and head hash with the verified manifest.
7. Exercise a read-only recovery check or the automated replay regression.
8. Change deployment configuration to the new path only after the checks pass.
9. Preserve the old database and backup until the new instance is accepted.

Restore deliberately refuses an existing target. Do not delete or overwrite an
active database to make the command succeed.

## Failure handling

- Hash, manifest, migration or chain mismatch: quarantine the backup and stop.
- SQLite integrity failure: stop and retain the file for forensic analysis.
- Lock timeout: treat the operation as uncommitted; never infer success.
- Partial copy or missing manifest: reject the backup.
- Schema newer than the running code: upgrade and review migrations; do not
  downgrade the database in place.

## Remaining production gaps

The manifest and chain head are stored beside or inside the same local trust
boundary. They detect accidental corruption and partial or mismatched copies,
not an attacker able to rewrite all files consistently. External signing or
anchoring, encrypted off-host retention and a real disaster-recovery drill are
future security/operations work.
