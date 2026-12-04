#!/usr/bin/env python3
"""E05 audit checks for QIE market-data modules. Synthetic data only, no network.

Run: python3 -I docs/audit/multidisciplinary/scripts/E05_data_checks.py
Each check prints PASS/FAIL/OBSERVED with a short explanation. Nothing in the
repository is modified; temporary files go to /tmp/qie-audit-E05/.
"""

import datetime
import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
TMP = "/tmp/qie-audit-E05"
os.makedirs(TMP, exist_ok=True)
UTC = datetime.timezone.utc


def load(folder, name):
    path = os.path.join(ROOT, folder, name + ".py")
    spec = importlib.util.spec_from_file_location("e05_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


adapter = load("qie-research", "alpaca_adapter")
dataset = load("qie-research", "alpaca_dataset")
calendar = load("qie-research", "alpaca_calendar")
clock = load("qie-research", "market_clock")
ecb = load("qie-research", "ecb_fx")
minute = load("qie-research", "alpaca_minute")
fetch = load("qie-research", "alpaca_fetch")
stream = load("qie-paper", "alpaca_stream")
health = load("qie-paper", "stream_health")
service = load("qie-paper", "stream_service")
runtime = load("qie-paper", "stream_runtime")
supervisor = load("qie-paper", "stream_supervisor")

RESULTS = []


def report(check, status, detail):
    RESULTS.append({"check": check, "status": status, "detail": detail})
    print("[%s] %s: %s" % (status, check, detail))


def bar(t, o="100", h="101", l="99", c="100.5", v=1000, n=10, vw="100.2"):
    return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": v, "n": n, "vw": vw}


def page(bars_by_symbol, token=None):
    return json.dumps({"bars": bars_by_symbol, "next_page_token": token}).encode()


def model(delay=5):
    return dataset.AvailabilityModel("qie.bar-end-delay.v1", delay,
                                     "EVENT_START_PLUS_TIMEFRAME_PLUS_DELAY", False, None)


# 1. Incomplete (in-progress) bar accepted if dataset creation is later than bar end.
def check_incomplete_bar():
    req = adapter.build_historical_request(("SPY",), datetime.datetime(2026, 3, 2, 14, 0, tzinfo=UTC),
                                           datetime.datetime(2026, 3, 2, 14, 35, tzinfo=UTC))
    retrieved = datetime.datetime(2026, 3, 2, 14, 32, tzinfo=UTC)  # bar 14:30-14:35 still forming
    raw = page({"SPY": [bar("2026-03-02T14:25:00Z"), bar("2026-03-02T14:30:00Z", v=12)]})
    parsed = adapter.parse_bars_page(raw, req, retrieved)
    created_late = datetime.datetime(2026, 3, 2, 14, 45, tzinfo=UTC)
    try:
        ds = dataset.build_dataset((parsed,), model(), (), created_late)
        last = ds.bars[-1]
        report("incomplete_bar_vs_retrieved_at", "FAIL",
               "bar %s ending %s was retrieved at %s (in progress) yet accepted with available_at %s; "
               "build_dataset compares only against created_at" % (
                   last.event_start.isoformat(), last.event_end.isoformat(), retrieved.isoformat(),
                   last.available_at.isoformat()))
    except dataset.DatasetError as exc:
        report("incomplete_bar_vs_retrieved_at", "PASS", "rejected: %s" % exc)
    try:
        dataset.build_dataset((parsed,), model(), (), retrieved + datetime.timedelta(seconds=1))
        report("incomplete_bar_immediate_creation", "FAIL", "accepted")
    except dataset.DatasetError as exc:
        report("incomplete_bar_immediate_creation", "PASS",
               "rejected when created right after retrieval (%s)" % exc)


# 2. Duplicates / out-of-order bars inside a page and across pages.
def check_duplicates():
    req = adapter.build_historical_request(("SPY",), datetime.datetime(2026, 3, 2, 14, 0, tzinfo=UTC),
                                           datetime.datetime(2026, 3, 2, 15, 0, tzinfo=UTC))
    r = datetime.datetime(2026, 3, 3, tzinfo=UTC)
    for name, rows in (("dup_in_page", [bar("2026-03-02T14:30:00Z"), bar("2026-03-02T14:30:00Z")]),
                       ("reorder_in_page", [bar("2026-03-02T14:35:00Z"), bar("2026-03-02T14:30:00Z")])):
        try:
            adapter.parse_bars_page(page({"SPY": rows}), req, r)
            report(name, "FAIL", "accepted")
        except adapter.AlpacaAdapterError as exc:
            report(name, "PASS", str(exc))
    p1 = adapter.parse_bars_page(page({"SPY": [bar("2026-03-02T14:30:00Z")]}, "tok"), req, r)
    req2 = adapter.build_historical_request(req.symbols, req.start, req.end, "tok")
    p2 = adapter.parse_bars_page(page({"SPY": [bar("2026-03-02T14:30:00Z", v=5)]}), req2, r)
    try:
        dataset.build_dataset((p1, p2), model(), (), r)
        report("dup_across_pages", "FAIL", "accepted")
    except dataset.DatasetError as exc:
        report("dup_across_pages", "PASS", str(exc))
    # Out-of-session bars (pre-market 08:00 ET) are not filtered by adapter/dataset.
    p3 = adapter.parse_bars_page(page({"SPY": [bar("2026-03-02T13:00:00Z")]}), req._replace(
        start=datetime.datetime(2026, 3, 2, 12, 0, tzinfo=UTC)) if False else
        adapter.build_historical_request(("SPY",), datetime.datetime(2026, 3, 2, 12, 0, tzinfo=UTC),
                                         datetime.datetime(2026, 3, 2, 15, 0, tzinfo=UTC)), r)
    ds = dataset.build_dataset((p3,), model(), (), r)
    report("premarket_bar_in_frozen_dataset", "OBSERVED",
           "pre-market bar %s kept in frozen dataset (%d bars); filtering is deferred to "
           "replay_pipeline.generate using the calendar" % (ds.bars[0].event_start.isoformat(), len(ds.bars)))
    # Zero-volume bar with positive vwap: adapter rejects vwap==0
    try:
        adapter.parse_bars_page(page({"SPY": [bar("2026-03-02T14:30:00Z", v=0, n=0, vw="0")]}), req, r)
        report("zero_vwap_bar", "OBSERVED", "accepted")
    except adapter.AlpacaAdapterError as exc:
        report("zero_vwap_bar", "OBSERVED", "rejected whole page: %s" % exc)


# 3. DST and half-day sessions through the calendar adapter.
def check_calendar():
    rows = [
        {"date": "2026-03-06", "open": "09:30", "close": "16:00"},   # EST (UTC-5)
        {"date": "2026-03-09", "open": "09:30", "close": "16:00"},   # first EDT day (UTC-4)
        {"date": "2026-10-30", "open": "09:30", "close": "16:00"},   # EDT, Europe already on winter time
        {"date": "2026-11-02", "open": "09:30", "close": "16:00"},   # first EST day
        {"date": "2026-11-27", "open": "09:30", "close": "13:00"},   # day after Thanksgiving
        {"date": "2026-12-24", "open": "09:30", "close": "13:00"},
    ]
    snap = calendar.parse_snapshot(rows, "a" * 64, datetime.datetime(2026, 12, 1, tzinfo=UTC), clock)
    got = {s.session_date: (s.open_at.strftime("%H:%M"), s.close_at.strftime("%H:%M"), s.early_close)
           for s in snap.sessions}
    expected = {"2026-03-06": ("14:30", "21:00", False), "2026-03-09": ("13:30", "20:00", False),
                "2026-10-30": ("13:30", "20:00", False), "2026-11-02": ("14:30", "21:00", False),
                "2026-11-27": ("14:30", "18:00", True), "2026-12-24": ("14:30", "18:00", True)}
    report("calendar_dst_and_half_days", "PASS" if got == expected else "FAIL", json.dumps(got))
    m = datetime.datetime(2026, 11, 27, 18, 5, tzinfo=UTC)
    report("half_day_phase_after_13ET", "PASS" if clock.market_phase(snap, m) == clock.MarketPhase.POST
           else "FAIL", str(clock.market_phase(snap, m)))
    try:
        clock.require_regular_session(snap, datetime.datetime(2026, 11, 27, 17, 55, tzinfo=UTC),
                                      datetime.datetime(2026, 11, 27, 18, 0, tzinfo=UTC))
        clock.require_regular_session(snap, datetime.datetime(2026, 11, 27, 18, 0, tzinfo=UTC),
                                      datetime.datetime(2026, 11, 27, 18, 5, tzinfo=UTC))
        report("half_day_bar_after_close", "FAIL", "accepted")
    except clock.ClockError as exc:
        report("half_day_bar_after_close", "PASS", exc.reason.value)


# 4. ECB FX: holiday, staleness, publication-time conservatism.
def ecb_xml(days):
    cubes = "".join('<Cube time="%s"><Cube currency="USD" rate="%s"/><Cube currency="JPY" rate="160"/></Cube>'
                    % (d, r) for d, r in days)
    return ('<?xml version="1.0"?><gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" '
            'xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube>%s</Cube></gesmes:Envelope>'
            % cubes).encode()


def check_fx():
    # 2026-04-03 Good Friday and 2026-04-06 Easter Monday are TARGET holidays; NYSE closed Fri, OPEN Mon.
    days = [("2026-04-06", "9.9")] if False else [("2026-04-01", "1.0800"), ("2026-04-02", "1.0850"),
                                                    ("2026-04-07", "1.0900")]
    snap = ecb.parse_history(ecb_xml(days), datetime.datetime(2026, 4, 7, 16, tzinfo=UTC))
    easter_monday = datetime.datetime(2026, 4, 6, 15, 0, tzinfo=UTC)
    r = ecb.rate_at(snap, easter_monday)
    report("fx_easter_monday", "OBSERVED",
           "decision on Easter Monday 2026-04-06 15:00Z uses ECB rate of %s (age %s); conservative "
           "but stale by one business day plus holidays" % (r.event_at.date(), easter_monday - r.event_at))
    same_day = datetime.datetime(2026, 4, 7, 19, 0, tzinfo=UTC)  # after 16:00 CET publication
    r2 = ecb.rate_at(snap, same_day)
    report("fx_same_day_after_publication", "OBSERVED",
           "at 2026-04-07 19:00Z (rate published ~14:00Z) the selected rate is %s: QIE lags by design "
           "until 00:00Z next day" % r2.event_at.date())
    far = datetime.datetime(2026, 7, 1, 15, tzinfo=UTC)
    try:
        r3 = ecb.rate_at(snap, far)
        report("fx_staleness_limit", "FAIL",
               "rate from %s accepted for decision %s (%d days old): rate_at has no maximum age" % (
                   r3.event_at.date(), far.date(), (far - r3.event_at).days))
    except ecb.EcbFxError as exc:
        report("fx_staleness_limit", "PASS", str(exc))
    # Future observation
    try:
        ecb.parse_history(ecb_xml([("2026-04-08", "1.1")]), datetime.datetime(2026, 4, 7, 23, tzinfo=UTC))
        report("fx_future_row", "FAIL", "accepted")
    except ecb.EcbFxError as exc:
        report("fx_future_row", "PASS", str(exc))
    # Pending holiday: an ECB "no fixing" day with an earlier retrieved snapshot
    # TARGET 2026-05-01 (Labour Day) NYSE open
    snap2 = ecb.parse_history(ecb_xml([("2026-04-30", "1.12")]), datetime.datetime(2026, 5, 1, 20, tzinfo=UTC))
    r4 = ecb.rate_at(snap2, datetime.datetime(2026, 5, 1, 15, tzinfo=UTC))
    report("fx_may_day", "PASS" if r4.event_at.date() == datetime.date(2026, 4, 30) else "FAIL",
           "May 1st uses %s" % r4.event_at.date())


# 5. IEX sparse minute: no IEX trade in a minute -> stream gap that historical repair cannot fill.
class Creds:
    def headers(self):
        return {"APCA-API-KEY-ID": "x", "APCA-API-SECRET-KEY": "y"}


def check_sparse_minute_gap():
    base = int(datetime.datetime(2026, 3, 2, 15, 0, tzinfo=UTC).timestamp() // 60)
    # Historical repair: IEX has no bar for base+1 (no IEX trade); returns empty list.
    def sender(method, url, headers, body, timeout):
        return fetch.HttpResponse(200, json.dumps({"bars": [], "next_page_token": None}).encode())
    try:
        minute.fetch_gap("XYZ", base + 1, base + 1, Creds(), sender,
                         lambda: datetime.datetime.now(UTC), stream, fetch)
        report("sparse_minute_repair", "PASS", "accepted empty repair")
    except minute.MinuteRepairError as exc:
        report("sparse_minute_repair", "FAIL",
               "a minute without IEX trades can never be repaired: %s" % exc)
    # Stream health: the gap stays OPEN and health is DEGRADED forever.
    path = os.path.join(TMP, "health-%d.sqlite3" % os.getpid())
    if os.path.exists(path):
        os.unlink(path)
    con = health.connect(path)
    for m in (base, base + 2):
        b = stream.MinuteBar("XYZ", datetime.datetime.fromtimestamp(m * 60, UTC), "1", "1", "1", "1",
                             "10", 1, "1")
        health.record_bar(con, b, datetime.datetime.fromtimestamp(m * 60 + 62, UTC))
    health.record_component(con, "TRADE_LISTENING", datetime.datetime.fromtimestamp(base * 60, UTC))
    h = health.health(con, datetime.datetime.fromtimestamp((base + 3) * 60, UTC), 90, ("XYZ",))
    report("sparse_minute_health", "FAIL" if h.status == "DEGRADED" and h.open_gaps else "PASS",
           "status=%s open_gaps=%s" % (h.status, h.open_gaps))
    con.close()


# 6. Stream service end-to-end with fake socket: gap repair failure kills the market loop.
class FakeSocket:
    def __init__(self, frames):
        self.frames = list(frames)

    def recv(self):
        if self.frames:
            return self.frames.pop(0)
        raise ConnectionError("eof")

    def send(self, data):
        pass

    def close(self):
        pass


class IdleTradeSocket(FakeSocket):
    def __init__(self):
        super().__init__([json.dumps({"stream": "authorization", "data": {"status": "authorized"}}),
                          json.dumps({"stream": "listening", "data": {"streams": ["trade_updates"]}})])

    def recv_stream(self, stop_requested):
        import time
        time.sleep(0.01)
        return None


def check_service_dies():
    start = datetime.datetime(2026, 3, 2, 15, 0, tzinfo=UTC)
    now = [start + datetime.timedelta(minutes=10)]

    connections = [0]

    def frames():
        out = [json.dumps([{"T": "success", "msg": "connected"}]),
               json.dumps([{"T": "success", "msg": "authenticated"}]),
               json.dumps([{"T": "subscription", "bars": ["XYZ"]}])]
        connections[0] += 1
        # first connection: minutes 0 and 2 (minute 1 had no IEX trade); each
        # reconnection delivers only the next new minute, as a live feed would.
        minutes = (0, 2) if connections[0] == 1 else (connections[0] + 1,)
        for m in minutes:
            t = (start + datetime.timedelta(minutes=m)).isoformat().replace("+00:00", "Z")
            out.append(json.dumps([{"T": "b", "S": "XYZ", "t": t, "o": 1, "h": 1, "l": 1, "c": 1,
                                    "v": 10, "n": 1, "vw": 1}]))
        return out

    def factory(url):
        if "stream" in url and "data" in url:
            return FakeSocket(frames())
        return IdleTradeSocket()

    def hsender(method, url, headers, body, timeout):
        return fetch.HttpResponse(200, json.dumps({"bars": [], "next_page_token": None}).encode())

    root = tempfile.mkdtemp(prefix="svc-", dir=TMP)
    mods = {"alpaca_stream": stream, "alpaca_fetch": fetch, "stream_health": health,
            "alpaca_minute": minute, "stream_runtime": runtime, "stream_supervisor": supervisor,
            "trade_updates": None, "oms": None}
    try:
        service.run(Creds(), ("XYZ",), root, 5, mods, start, start + datetime.timedelta(hours=5),
                    socket_factory=factory, sleep=lambda s: None, now_fn=lambda: now[0],
                    historical_sender=hsender)
        report("stream_service_sparse_gap", "OBSERVED", "service returned")
    except Exception as exc:  # noqa
        con = sqlite3.connect(os.path.join(root, "stream-health.sqlite3"))
        failures = con.execute("SELECT payload_json FROM stream_events WHERE event_type='MARKET_FAILURE'").fetchall()
        failures = [row for row in failures]
        con.close()
        report("stream_service_sparse_gap", "FAIL",
               "service raised %s; %d MARKET_FAILURE events, classes=%s" % (
                   exc.__class__.__name__, len(failures),
                   [json.loads(row[0])["class"] for row in failures]))


# 7. Calendar adapter accepts date-only DST rule; pre-2007 data rejected by market_clock.
def check_pre2007():
    try:
        calendar.parse_snapshot([{"date": "2006-04-03", "open": "09:30", "close": "16:00"}], "b" * 64,
                                datetime.datetime(2026, 1, 1, tzinfo=UTC), clock)
        report("pre2007_calendar", "FAIL", "accepted")
    except clock.ClockError as exc:
        report("pre2007_calendar", "PASS", "fails closed: %s" % exc)


if __name__ == "__main__":
    for fn in (check_incomplete_bar, check_duplicates, check_calendar, check_fx,
               check_sparse_minute_gap, check_service_dies, check_pre2007):
        try:
            fn()
        except Exception as exc:  # noqa
            report(fn.__name__, "ERROR", "%s: %s" % (exc.__class__.__name__, exc))
    with open(os.path.join(TMP, "E05_data_checks.json"), "w") as out:
        json.dump(RESULTS, out, indent=1)
    sys.exit(0)
