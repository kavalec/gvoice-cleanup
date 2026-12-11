import datetime as dt

from gvoice_cleanup.cleaner import Cleaner, CsvLog
from fakes import FakeVoice, items

TODAY = dt.date(2026, 12, 9)
CUTOFF = TODAY - dt.timedelta(days=31)      # 2026-11-08

NEW = ["2:57 PM", "Dec 8, 1:00 PM", "Nov 20, 9:00 AM", "Nov 8, 2026"]
OLD = ["Nov 7, 2026", "Oct 1, 2026", "Aug 9, 2013", "Sunday, October 18 2026, 7:50 PM"]


def make(tmp_path, voice, **kw):
    log = CsvLog(tmp_path / "log.csv")
    kw.setdefault("delay", 0)
    return Cleaner(voice, CUTOFF, log, today=TODAY, say=lambda m: None, **kw), log


def keys(voice, section):
    return {k for k, _ in voice.store[section]}


def test_deletes_only_old_items(tmp_path):
    data = {"voicemail": items("v", NEW + ["Yesterday"] + OLD)}
    v = FakeVoice(data, batch=50)
    c, log = make(tmp_path, v)
    res = c.clean_section("voicemail")
    log.close()
    assert res.deleted == len(OLD)
    assert res.verified_clean
    remaining = [t for _, t in v.store["voicemail"]]
    assert len(remaining) == len(NEW) + 1          # new ones and the undated one
    assert all("2013" not in t and "Oct" not in t for t in remaining)
    rows = (tmp_path / "log.csv").read_text().splitlines()
    assert len(rows) == 1 + len(OLD)


def test_reloads_until_older_items_stop_appearing(tmp_path):
    # 3 new items then 20 old ones, but Voice only loads 8 per page load,
    # so each pass can reach 5 old ones: 4 passes, then a 5th that finds none.
    data = {"messages": items("m", NEW[:3] + ["Oct 1, 2026"] * 20)}
    v = FakeVoice(data, batch=8)
    c, log = make(tmp_path, v)
    res = c.clean_section("messages")
    log.close()
    assert res.deleted == 20
    assert res.passes == 5
    assert res.verified_clean
    assert len(v.store["messages"]) == 3


def test_max_passes_stops_and_says_more_may_remain(tmp_path):
    data = {"spam": items("s", ["Oct 1, 2026"] * 30)}
    v = FakeVoice(data, batch=5)
    c, log = make(tmp_path, v, max_passes=2)
    res = c.clean_section("spam")
    log.close()
    assert res.deleted == 10
    assert res.more_may_remain and not res.verified_clean


def test_wrong_section_deletes_nothing(tmp_path):
    # Asking for Spam lands on Messages: the silent failure from the live run.
    data = {"messages": items("m", OLD), "spam": items("s", OLD)}
    v = FakeVoice(data, batch=50, misroute={"spam": "messages"})
    c, log = make(tmp_path, v)
    res = c.clean_section("spam")
    log.close()
    assert res.wrong_section
    assert v.deleted == []
    assert len(v.store["messages"]) == len(OLD)


def test_max_deletes_counts_across_sections(tmp_path):
    data = {"voicemail": items("v", OLD), "spam": items("s", OLD)}
    v = FakeVoice(data, batch=50)
    c, log = make(tmp_path, v, max_deletes=5)
    r1 = c.clean_section("voicemail")
    r2 = c.clean_section("spam")
    log.close()
    assert r1.deleted + r2.deleted == 5
    assert r2.more_may_remain


def test_flaky_item_is_retried_and_stuck_item_is_skipped(tmp_path):
    data = {"voicemail": items("v", OLD)}
    v = FakeVoice(data, batch=50, flaky={"v0": 2, "v1": 99})
    c, log = make(tmp_path, v)
    res = c.clean_section("voicemail")
    log.close()
    assert ("voicemail", "v0") in v.deleted     # worked on the third try
    assert "v1" in keys(v, "voicemail")         # gave up after 3 tries
    assert res.failed == 1
    assert res.deleted == len(OLD) - 1
    assert not res.verified_clean              # one old item is still there


def test_dry_run_deletes_nothing(tmp_path):
    data = {"voicemail": items("v", NEW + OLD)}
    v = FakeVoice(data, batch=50)
    c, log = make(tmp_path, v)
    res = c.dry_run_section("voicemail")
    log.close()
    assert res.would_delete == len(OLD)
    assert v.deleted == []


def test_empty_section(tmp_path):
    v = FakeVoice({"spam": []})
    c, log = make(tmp_path, v)
    res = c.clean_section("spam")
    log.close()
    assert res.deleted == 0 and res.verified_clean and not res.wrong_section
