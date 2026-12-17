"""Calendar-relative deadlines shared by research replay and paper supervision."""

import datetime as dt
from typing import NamedTuple


class Window(NamedTuple):
    entry_cutoff: dt.datetime
    flat_by: dt.datetime
    escalation: dt.datetime


def from_close(close):
    if not isinstance(close, dt.datetime) or close.utcoffset() is None:
        raise ValueError("verified timezone-aware session close required")
    utc = close.astimezone(dt.timezone.utc)
    return Window(utc - dt.timedelta(minutes=15), utc - dt.timedelta(minutes=5),
                  utc - dt.timedelta(minutes=2))
