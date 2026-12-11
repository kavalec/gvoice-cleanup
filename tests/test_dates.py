import datetime as dt

from gvoice_cleanup.dates import is_older_than, parse_item_date

TODAY = dt.date(2026, 12, 9)


def test_long_format_from_message_threads():
    assert parse_item_date("Alex\nSunday, October 18 2026, 7:50 PM\nSee you then",
                           TODAY) == dt.date(2026, 10, 18)


def test_short_format_with_year():
    assert parse_item_date("(555) 010-0000  Aug 9, 2013", TODAY) == dt.date(2013, 8, 9)


def test_short_format_this_year():
    assert parse_item_date("Voicemail  Nov 18, 2:21 PM", TODAY) == dt.date(2026, 11, 18)


def test_short_format_wraps_to_last_year():
    jan2 = dt.date(2027, 1, 2)
    assert parse_item_date("Dec 30, 9:15 AM", jan2) == dt.date(2026, 12, 30)


def test_time_only_means_today_and_is_never_deleted():
    assert parse_item_date("Ann  2:57 PM  Call me back", TODAY) is None
    assert not is_older_than("2:57 PM", TODAY, TODAY)


def test_unreadable_rows_are_never_deleted():
    assert parse_item_date("Yesterday", TODAY) is None
    assert parse_item_date("", TODAY) is None
    assert not is_older_than("Yesterday", dt.date(2100, 1, 1), TODAY)


def test_cutoff_is_strict():
    cutoff = dt.date(2026, 11, 8)
    assert is_older_than("Nov 7, 2026", cutoff, TODAY)
    assert not is_older_than("Nov 8, 2026", cutoff, TODAY)
    assert not is_older_than("Nov 9, 2026", cutoff, TODAY)


def test_feb_29_without_year_in_non_leap_year():
    # 2027 isn't a leap year and 2026 isn't either: can't be dated, so kept.
    assert parse_item_date("Feb 29, 3:00 PM", dt.date(2027, 3, 1)) is None
    assert parse_item_date("Feb 29, 3:00 PM", dt.date(2029, 3, 1)) == dt.date(2028, 2, 29)
