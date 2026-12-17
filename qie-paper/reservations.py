#!/usr/bin/env python3
"""Durable risk reservations for QIE paper release."""

from pathlib import Path
import importlib.util
import datetime
import hashlib
import json
import sqlite3


_policy_spec = importlib.util.spec_from_file_location(
    "qie_capital_policy", Path(__file__).resolve().parents[1] / "qie-research" / "policy.py")
policy = importlib.util.module_from_spec(_policy_spec)
_policy_spec.loader.exec_module(policy)


class PaperReservationError(ValueError):
    pass


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(datetime.timezone.utc)


def _is_hash(value):
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _hash(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_risk_reservations (
            reservation_id TEXT PRIMARY KEY,
            recommendation_hash TEXT NOT NULL UNIQUE,
            risk_decision_hash TEXT NOT NULL,
            risk_minor INTEGER NOT NULL,
            notional_minor INTEGER NOT NULL,
            issued_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            status TEXT NOT NULL,
            intent_hash TEXT,
            row_hash TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS paper_owner_nonces (
            nonce TEXT PRIMARY KEY,
            permit_mac TEXT NOT NULL UNIQUE,
            intent_hash TEXT NOT NULL,
            consumed_at TEXT NOT NULL
        )
    """)
    connection.execute("""CREATE TABLE IF NOT EXISTS paper_reserved_releases(
        reservation_id TEXT PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL)""")
    return connection


def _projection(rec_hash, risk_hash, risk_minor, notional_minor,
                issued_at, expires_at, status, intent_hash):
    return {
        "recommendation_hash": rec_hash,
        "risk_decision_hash": risk_hash,
        "risk_minor": risk_minor,
        "notional_minor": notional_minor,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "status": status,
        "intent_hash": intent_hash,
    }


def derive_reservation_id(recommendation_id, risk_decision_hash):
    if not str(recommendation_id).strip() or not _is_hash(risk_decision_hash):
        raise PaperReservationError("reservation identity input is invalid")
    return "paper-res-" + _hash({
        "recommendation_id": str(recommendation_id),
        "risk_decision_hash": risk_decision_hash,
    })[:24]


def _capacity(connection, at, risk, notional):
    limits = policy.DEFAULT_POLICY.risk
    count = 1
    # Check status and expiry before filtering. A damaged RELEASED flag must
    # not make exposure invisible to the next transaction.
    for row in connection.execute("""SELECT recommendation_hash, risk_decision_hash,
            risk_minor, notional_minor, issued_at, expires_at, status, intent_hash,
            row_hash FROM paper_risk_reservations"""):
        if (row[-1] != _hash(_projection(*row[:-1])) or row[6] not in
                {"ACTIVE", "BOUND", "RELEASED"}):
            raise PaperReservationError("paper reservation integrity check failed")
        if row[6] == "RELEASED" or (row[6] == "ACTIVE" and
                                    datetime.datetime.fromisoformat(row[5]) <= at):
            continue
        risk += row[2]
        notional += row[3]
        count += 1
    if risk > limits.max_open_risk_minor or notional > policy.GROSS_MINOR:
        raise PaperReservationError("aggregate paper risk or gross exposure limit exceeded")
    if count > limits.max_open_positions:
        raise PaperReservationError("aggregate paper position limit exceeded")


def reserve(connection, reservation_id, recommendation_hash, risk_decision_hash, risk_minor,
            notional_minor, issued_at, expires_at, *, release=None):
    issued_at, expires_at = _utc(issued_at), _utc(expires_at)
    if (not _is_hash(recommendation_hash) or not _is_hash(risk_decision_hash)
            or issued_at is None or expires_at is None or issued_at >= expires_at
            or not isinstance(risk_minor, int) or isinstance(risk_minor, bool)
            or not 1 <= risk_minor <= policy.DEFAULT_POLICY.risk.max_trade_risk_minor
            or not isinstance(notional_minor, int) or isinstance(notional_minor, bool)
            or not 1 <= notional_minor <= policy.SYMBOL_MINOR):
        raise PaperReservationError("paper reservation request is invalid")
    if (not isinstance(reservation_id, str) or not reservation_id.startswith("paper-res-")
            or len(reservation_id) != 34):
        raise PaperReservationError("paper reservation ID is invalid")
    connection.execute("BEGIN IMMEDIATE")
    try:
        _capacity(connection, issued_at, risk_minor, notional_minor)
        projection = _projection(
            recommendation_hash, risk_decision_hash, risk_minor, notional_minor,
            issued_at.isoformat(), expires_at.isoformat(), "ACTIVE", None,
        )
        row_hash = _hash(projection)
        connection.execute(
            """INSERT INTO paper_risk_reservations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (reservation_id, recommendation_hash, risk_decision_hash,
             risk_minor, notional_minor, issued_at.isoformat(),
             expires_at.isoformat(), "ACTIVE", None, row_hash),
        )
        if release is not None:
            data = release._asdict()
            for name in ("decision_at", "expires_at"):
                data[name] = _utc(data[name]).isoformat()
            if (data["reservation_id"], data["recommendation_hash"], data["risk_decision_hash"],
                data["risk_minor"], data["notional_minor"], data["expires_at"]) != (
                    reservation_id, recommendation_hash, risk_decision_hash,
                    risk_minor, notional_minor, expires_at.isoformat()):
                raise PaperReservationError("release does not match reservation")
            connection.execute("INSERT INTO paper_reserved_releases VALUES(?,?,?)",
                               (reservation_id, json.dumps(data, sort_keys=True), _hash(data)))
        connection.execute("COMMIT")
        return reservation_id
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise PaperReservationError("paper reservation already exists") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise


def validate_active(connection, release, intent, now):
    now = _utc(now)
    row = connection.execute(
        """SELECT recommendation_hash, risk_decision_hash, risk_minor,
                  notional_minor, issued_at, expires_at, status,
                  intent_hash, row_hash
           FROM paper_risk_reservations WHERE reservation_id = ?""",
        (getattr(release, "reservation_id", None),),
    ).fetchone()
    if row is None or now is None:
        raise PaperReservationError("paper reservation is missing")
    projection = _projection(*row[:-1])
    if row[-1] != _hash(projection):
        raise PaperReservationError("paper reservation integrity check failed")
    if (row[0] != release.recommendation_hash
            or row[1] != release.risk_decision_hash
            or row[2] != release.risk_minor or row[3] != release.notional_minor
            or row[6] not in {"ACTIVE", "BOUND"}
            or now < datetime.datetime.fromisoformat(row[4])
            or now >= datetime.datetime.fromisoformat(row[5])
            or (row[7] is not None and row[7] != intent.intent_hash)):
        raise PaperReservationError("paper reservation does not match release")
    return True


def permit_candidate(connection, recommendation_hash, now):
    now = _utc(now)
    if now is None or not _is_hash(recommendation_hash):
        raise PaperReservationError("permit candidate identity is invalid")
    row = connection.execute(
        """SELECT reservation_id, recommendation_hash, risk_decision_hash,
                  risk_minor, notional_minor, issued_at, expires_at, status,
                  intent_hash, row_hash
           FROM paper_risk_reservations WHERE recommendation_hash = ?""",
        (recommendation_hash,),
    ).fetchone()
    if row is None or row[-1] != _hash(_projection(*row[1:-1])):
        raise PaperReservationError("permit candidate is missing or corrupted")
    if row[7] != "ACTIVE" or row[8] is not None or not (
                                    datetime.datetime.fromisoformat(row[5]) <= now
                                    < datetime.datetime.fromisoformat(row[6])):
        raise PaperReservationError("permit candidate is not an active entry")
    return {"reservation_id": row[0], "recommendation_hash": row[1],
            "risk_decision_hash": row[2], "risk_minor": row[3], "notional_minor": row[4],
            "expires_at": row[6]}


def permit_release(connection, recommendation_hash, now, oms):
    candidate = permit_candidate(connection, recommendation_hash, now)
    row = connection.execute("SELECT payload,digest FROM paper_reserved_releases WHERE reservation_id=?",
                             (candidate["reservation_id"],)).fetchone()
    if not row:
        raise PaperReservationError("complete reserved release required")
    data = json.loads(row[0])
    if (not isinstance(data, dict) or _hash(data) != row[1]
            or set(data) != set(oms.RecommendationRelease._fields)
            or any(data[k] != v for k, v in candidate.items())
            or data["status"] != "READY_FOR_OWNER_PAPER_APPROVAL"):
        raise PaperReservationError("invalid or preview-only reserved release")
    for name in ("decision_at", "expires_at"):
        data[name] = datetime.datetime.fromisoformat(data[name])
    return oms.RecommendationRelease(**data)


def bind_intent(connection, reservation_id, intent_hash, now,
                permit_nonce=None, permit_mac=None):
    now = _utc(now)
    if (now is None or not _is_hash(intent_hash)
            or ((permit_nonce is None) != (permit_mac is None))
            or (permit_nonce is not None and
                (not isinstance(permit_nonce, str) or len(permit_nonce) != 32
                 or not all(char in "0123456789abcdef" for char in permit_nonce)
                 or not _is_hash(permit_mac)))):
        raise PaperReservationError("reservation bind input is invalid")
    connection.execute("BEGIN IMMEDIATE")
    try:
        row = connection.execute(
            """SELECT recommendation_hash, risk_decision_hash, risk_minor,
                      notional_minor, issued_at, expires_at, status,
                      intent_hash, row_hash
               FROM paper_risk_reservations WHERE reservation_id = ?""",
            (reservation_id,),
        ).fetchone()
        if row is None:
            raise PaperReservationError("paper reservation is missing")
        if row[-1] != _hash(_projection(*row[:-1])):
            raise PaperReservationError("paper reservation integrity check failed")
        if row[6] == "BOUND" and row[7] == intent_hash and permit_nonce is None:
            connection.execute("COMMIT")
            return True
        if row[6] != "ACTIVE" or not (datetime.datetime.fromisoformat(row[4]) <= now
                                      < datetime.datetime.fromisoformat(row[5])):
            raise PaperReservationError("paper reservation is not bindable")
        if permit_nonce is not None:
            connection.execute(
                "INSERT INTO paper_owner_nonces VALUES(?,?,?,?)",
                (permit_nonce, permit_mac, intent_hash, now.isoformat()),
            )
        projection = _projection(
            row[0], row[1], row[2], row[3], row[4], row[5], "BOUND", intent_hash,
        )
        connection.execute(
            """UPDATE paper_risk_reservations
               SET status = 'BOUND', intent_hash = ?, row_hash = ?
               WHERE reservation_id = ? AND status = 'ACTIVE'""",
            (intent_hash, _hash(projection), reservation_id),
        )
        connection.execute("COMMIT")
        return True
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise PaperReservationError("owner permit nonce was already consumed") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise


def release(connection, reservation_id, *, closed_intent=None, runtime=None, modules=None):
    connection.execute("BEGIN IMMEDIATE")
    try:
        row = connection.execute(
            """SELECT recommendation_hash, risk_decision_hash, risk_minor,
                      notional_minor, issued_at, expires_at, status,
                      intent_hash, row_hash
               FROM paper_risk_reservations WHERE reservation_id = ?""",
            (reservation_id,),
        ).fetchone()
        if row is None:
            raise PaperReservationError("paper reservation is missing or released")
        if row[-1] != _hash(_projection(*row[:-1])):
            raise PaperReservationError("paper reservation integrity check failed")
        if closed_intent is not None:
            if runtime is None or modules is None or runtime.reservations is not connection:
                raise PaperReservationError("verified settlement required")
            state = modules["oms"].get_state(runtime.oms, closed_intent.intent_id)
            if (state.intent != closed_intent or state.bracket_status != "CLOSED"
                    or state.intent.reservation_id != reservation_id):
                raise PaperReservationError("confirmed OMS closure required")
            modules["risk_ledger"].verify(runtime.risk)
            events = runtime.risk.execute(
                "SELECT payload_json FROM paper_risk_events WHERE event_type='SETTLEMENT' "
                "AND json_extract(payload_json,'$.recommendation_hash')=?", (row[0],)).fetchall()
            details = json.loads(events[0][0])["details"] if len(events) == 1 else {}
            executions = tuple(e for leg in state.bracket_legs for e in leg.execution_ids)
            if (not executions or details.get("intent") != state.intent.intent_hash
                    or tuple(f["execution_id"] for f in details.get("fills", ())) != executions):
                raise PaperReservationError("verified settlement required")
            if row[7] != closed_intent.intent_hash or row[0] != closed_intent.recommendation_hash:
                raise PaperReservationError("closed intent mismatch")
            if row[6] == "RELEASED":
                connection.execute("COMMIT")
                return False
        elif row[6] != "ACTIVE":
            raise PaperReservationError("bound reservation requires confirmed closure")
        projection = _projection(
            row[0], row[1], row[2], row[3], row[4], row[5], "RELEASED", row[7],
        )
        connection.execute(
            "UPDATE paper_risk_reservations SET status = 'RELEASED', row_hash = ? WHERE reservation_id = ?",
            (_hash(projection), reservation_id),
        )
        connection.execute("COMMIT")
        return True
    except Exception:
        connection.execute("ROLLBACK")
        raise


def validate_and_bind(connection, release, intent, now, permit):
    validate_active(connection, release, intent, now)
    return bind_intent(connection, release.reservation_id, intent.intent_hash, now,
                       permit.nonce, permit.approval_hash)
