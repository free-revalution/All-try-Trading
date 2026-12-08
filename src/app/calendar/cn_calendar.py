"""CN trading calendar helpers (thin wrapper over Qlib D.calendar)."""

from __future__ import annotations

from datetime import date, datetime

from qlib.data import D


def to_ts(d: date | datetime | str):
    return d


def is_trading_day(d: date | datetime | str) -> bool:
    cal = D.calendar(start_time=d, end_time=d)
    return len(cal) > 0


def previous_trading_day(d: date | datetime | str):
    cal = D.calendar(end_time=d)
    if len(cal) == 0:
        raise ValueError(f"no trading day on or before {d}")
    # If d itself is a trading day, return prior; else last available
    if str(cal[-1].date() if hasattr(cal[-1], "date") else cal[-1]) == str(d):
        if len(cal) < 2:
            raise ValueError("no previous trading day")
        return cal[-2]
    return cal[-1]
