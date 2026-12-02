#!/usr/bin/env python3
"""Scheduled first-availability collector for one completed Alpaca IEX bar."""

import datetime


class AvailabilityCollectorError(RuntimeError):
    pass


def next_five_minute_event_start(now):
    """Return the next UTC five-minute bar start after ``now``.

    The watcher uses this only to schedule a future observation; the
    collector still enforces the bounded first-availability contract.
    """
    now = _utc(now)
    if now is None:
        raise AvailabilityCollectorError("watcher clock must be timezone-aware")
    minute = (now.minute // 5) * 5
    current = now.replace(minute=minute, second=0, microsecond=0)
    return current + datetime.timedelta(minutes=5)


def _utc(value):
    if (not isinstance(value, datetime.datetime) or value.tzinfo is None
            or value.utcoffset() is None):
        return None
    return value.astimezone(datetime.timezone.utc)


def observe(symbol, event_start, credentials, sender, clock, sleep,
            adapter_module, fetch_module, evidence_module,
            polling_interval_seconds=2, maximum_wait_seconds=120):
    event_start = _utc(event_start)
    if (event_start is None or not all(callable(item) for item in (sender, clock, sleep))
            or not isinstance(polling_interval_seconds, (int, float))
            or not 0 < polling_interval_seconds <= 10
            or not isinstance(maximum_wait_seconds, (int, float))
            or maximum_wait_seconds <= 0):
        raise AvailabilityCollectorError("availability collector controls are invalid")
    event_end = event_start + datetime.timedelta(minutes=5)
    polling_started = _utc(clock())
    if polling_started is None or polling_started > event_end:
        raise AvailabilityCollectorError("collector must start no later than bar end")
    if polling_started < event_end:
        sleep((event_end - polling_started).total_seconds())
    request = adapter_module.build_historical_request((symbol,), event_start, event_end)
    deadline = event_end + datetime.timedelta(seconds=maximum_wait_seconds)
    last_absent_at = None
    absent_hash = None
    while True:
        pages = fetch_module.fetch_all(
            request, credentials, sender, clock, adapter_module,
            maximum_pages=1,
        )
        if len(pages) != 1:
            raise AvailabilityCollectorError("single-bar poll was unexpectedly paginated")
        page = pages[0]
        matches = [bar for bar in page.parsed_page.bars
                   if bar.symbol == symbol and bar.timestamp == event_start]
        if len(matches) > 1:
            raise AvailabilityCollectorError("polled bar was duplicated")
        if matches:
            if last_absent_at is None:
                raise AvailabilityCollectorError(
                    "bar was already present; first availability is not bounded",
                )
            return evidence_module.AvailabilityObservation(
                symbol, event_start, 300, polling_started, last_absent_at,
                page.retrieved_at, page.request_hash, absent_hash,
                page.response_hash,
            )
        last_absent_at, absent_hash = page.retrieved_at, page.response_hash
        now = _utc(clock())
        if now is None or now >= deadline:
            raise AvailabilityCollectorError("bar did not appear before collector deadline")
        sleep(min(polling_interval_seconds, (deadline - now).total_seconds()))
