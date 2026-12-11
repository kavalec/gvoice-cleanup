"""Reading the dates Google Voice shows on list rows (English UI).

Pure functions with no browser dependency, covered by tests/test_dates.py.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

_ML = ("January|February|March|April|May|June|July|August|"
       "September|October|November|December")
_MS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"

# "Sunday, October 18 2026, 7:50 PM"   (message threads)
_LONG_RE = re.compile(rf"\b({_ML}) (\d{{1,2}}),? (\d{{4}}),? \d{{1,2}}:\d{{2}}")
# "Aug 9, 2013"                         (older items, any section)
_SHORT_YEAR_RE = re.compile(rf"\b({_MS}) (\d{{1,2}}), (\d{{4}})\b")
# "Nov 18, 2:21 PM"                     (this year)
_SHORT_TIME_RE = re.compile(rf"\b({_MS}) (\d{{1,2}}), \d{{1,2}}:\d{{2}}")

_MONTH_NUM = {m: i for i, m in enumerate(_MS.split("|"), start=1)}


def _month(name: str) -> int:
    return _MONTH_NUM[name[:3]]


def parse_item_date(text: str, today: Optional[dt.date] = None) -> Optional[dt.date]:
    """Return the date shown on a list row, or None if it can't be told.

    None means "don't touch it": rows without a readable date are never
    deleted. Rows that show only a time ("2:57 PM") are from today, so they
    also return None (they are never old enough to delete).
    """
    today = today or dt.date.today()
    text = " ".join(text.split())

    m = _LONG_RE.search(text)
    if m:
        return dt.date(int(m[3]), _month(m[1]), int(m[2]))

    m = _SHORT_YEAR_RE.search(text)
    if m:
        return dt.date(int(m[3]), _month(m[1]), int(m[2]))

    m = _SHORT_TIME_RE.search(text)
    if m:
        # No year shown means within the last 12 months. "Dec 30" seen on
        # Jan 2 belongs to last year.
        for year in (today.year, today.year - 1):
            try:
                d = dt.date(year, _month(m[1]), int(m[2]))
            except ValueError:      # e.g. "Feb 29" in a non-leap year
                continue
            if d <= today:
                return d
        return None

    return None


def is_older_than(text: str, cutoff: dt.date, today: Optional[dt.date] = None) -> bool:
    """True only when the row has a readable date strictly before the cutoff."""
    d = parse_item_date(text, today)
    return d is not None and d < cutoff
