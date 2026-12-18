"""Observed listing history, never a backfill of earlier membership."""
import datetime
import hashlib
import os
import sqlite3
from contextlib import closing


class DirectoryError(ValueError):
    pass


FILES = {
    "nasdaqlisted": "Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares",
    "otherlisted": "ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol",
}
BASE = "https://www.nasdaqtrader.com/dynamic/SymDir/"


def _utc(value):
    if not isinstance(value, datetime.datetime) or value.utcoffset() is None:
        raise DirectoryError("aware observation time required")
    return value.astimezone(datetime.timezone.utc)


def _parse(name, raw):
    lines = raw.decode("utf-8-sig").strip().splitlines()
    if (len(lines) < 3 or lines[0].strip() != FILES[name]
            or not lines[-1].startswith("File Creation Time:")):
        raise DirectoryError("truncated or unexpected Nasdaq directory")
    fields = FILES[name].split("|")
    test = fields.index("Test Issue")
    symbols, seen = set(), set()
    for line in lines[1:-1]:
        row = line.split("|")
        if (len(row) != len(fields) or row[test] not in ("Y", "N")
                or not row[0].strip() or row[0] in seen):
            raise DirectoryError("invalid or duplicate directory row")
        seen.add(row[0])
        if row[test] == "N":
            symbols.add(row[0])
    if not symbols:
        raise DirectoryError("empty directory")
    return symbols


def _database(root):
    os.makedirs(root, exist_ok=True)
    db = sqlite3.connect(os.path.join(root, "listing-history.sqlite3"), timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS snapshots(day TEXT PRIMARY KEY, observed TEXT NOT NULL,"
               " path TEXT NOT NULL, digest TEXT NOT NULL)")
    return db


def as_of(root, at, artifacts):
    at = _utc(at)
    with closing(_database(root)) as db:
        row = db.execute("SELECT observed,path,digest FROM snapshots WHERE day=? AND observed<=?",
                         (at.date().isoformat(), at.isoformat())).fetchone()
    if not row:
        raise DirectoryError("no prior observation for requested UTC day")
    doc, digest = artifacts.load(row[1])
    if digest != row[2] or doc["available_at"] != row[0]:
        raise DirectoryError("listing history integrity failure")
    return doc


def freeze(root, public_get, assets, clock, artifacts):
    started = _utc(clock())
    day = started.date().isoformat()
    with closing(_database(root)) as db:
        if db.execute("SELECT 1 FROM snapshots WHERE day=?", (day,)).fetchone():
            raise DirectoryError("UTC day already pinned")
    sources, listed, records = {}, set(), {}
    for name in FILES:
        url = BASE + name + ".txt"
        response = public_get(url)
        if response.status_code != 200 or not isinstance(response.body, bytes):
            raise DirectoryError("listing file unavailable")
        listed.update(_parse(name, response.body))
        sources[name] = dict(url=url, sha256=hashlib.sha256(response.body).hexdigest(),
                             raw=response.body.decode("utf8"))
    for status in ("active", "inactive"):
        response = assets(status)
        if response.status_code != 200 or not isinstance(response.payload, list) or not response.payload:
            raise DirectoryError("missing listing status cohort")
        sources[status] = dict(sha256=response.response_hash, rows=response.payload)
        for item in response.payload:
            if (not isinstance(item, dict) or item.get("class") != "us_equity"
                    or item.get("status") != status or type(item.get("tradable")) is not bool
                    or any(not isinstance(item.get(k), str) or not item[k].strip()
                           for k in ("symbol", "id", "exchange")) or item["id"] in records):
                raise DirectoryError("invalid or conflicting asset identity")
            records[item["id"]] = dict(symbol=item["symbol"], status=status,
                                       exchange=item["exchange"], tradable=item["tradable"],
                                       directory_match=item["symbol"] in listed)
    end = _utc(clock())
    if end < started or end.date() != started.date():
        raise DirectoryError("collection crosses UTC day or clock regressed")
    document = dict(schema="qie.listings.v1", available_at=end.isoformat(), sources=sources,
                    records=records, certification_eligible=False)
    saved = artifacts.persist(root, "listings", document)
    restored, digest = artifacts.load(saved["path"])
    if restored != document or digest != saved["content_hash"]:
        raise DirectoryError("listing evidence readback mismatch")
    with closing(_database(root)) as db, db:
        try:
            db.execute("INSERT INTO snapshots VALUES (?,?,?,?)", (day, end.isoformat(), saved["path"], digest))
        except sqlite3.IntegrityError as exc:
            raise DirectoryError("UTC day already pinned") from exc
    return dict(day=day, records=len(records), status="RESEARCH_ONLY", **saved)


def has_day(root, day):
    with closing(_database(root)) as db:
        return db.execute("SELECT 1 FROM snapshots WHERE day=?", (day.isoformat(),)).fetchone() is not None


def collect(evidence_root, secret_path, modules, now_fn):
    client = modules["alpaca_client"]
    credentials = modules["secret_store"].load(secret_path, modules["config"].Credentials)

    def public_get(url):
        return modules["alpaca_fetch"].urllib_sender("GET", url, {}, None, 20)

    def assets(status):
        return client.execute(modules["config"].research_network_config(True), credentials,
                              client.directory_request(status), client.urllib_sender, timeout_seconds=30)

    return freeze(
        evidence_root, public_get, assets, now_fn, modules["artifact_io"])
