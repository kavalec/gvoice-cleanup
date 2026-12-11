"""The delete loop. It talks to Google Voice only through a small
`VoicePage` interface, so the logic can be tested without a browser
(see tests/test_cleaner.py and gvoice_cleanup/browser.py)."""
from __future__ import annotations

import csv
import datetime as dt
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

try:  # Python 3.8+
    from typing import Protocol
except ImportError:  # pragma: no cover
    Protocol = object  # type: ignore

from .dates import is_older_than, parse_item_date


class SectionSwitchError(Exception):
    """The browser isn't showing the section we asked for.

    In the first live run, a switch from Messages to Spam failed silently and
    the tool kept working in the wrong list. Now every open and every delete
    checks the section first, and the section stops if it doesn't match.
    """


class VoicePage(Protocol):
    def open(self, section: str) -> bool:
        """Load the section with a real page load. True if its list appeared."""

    def current_section(self) -> Optional[str]:
        """The section the browser is showing right now, from its address."""

    def rows(self) -> List[Dict[str, str]]:
        """Rows currently drawn on screen: [{"key": ..., "text": ...}]."""

    def scroll(self, to_top: bool = False) -> bool:
        """Scroll the list down one screen (or to the top). True at the bottom."""

    def delete(self, key: str) -> None:
        """Open the row, More options > Delete > confirm, and wait until it's
        gone. Raises on any failure."""

    def dismiss(self) -> None:
        """Close any open menu or dialog."""


# ---------------------------------------------------------------------------
class CsvLog:
    FIELDS = ("timestamp", "section", "action", "item_date", "summary")

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._f = path.open("w", newline="", encoding="utf-8")
        self._w = csv.DictWriter(self._f, fieldnames=self.FIELDS)
        self._w.writeheader()

    def write(self, section: str, action: str, text: str, today: dt.date) -> None:
        d = parse_item_date(text, today)
        self._w.writerow({
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
            "section": section,
            "action": action,
            "item_date": d.isoformat() if d else "",
            "summary": " ".join(text.split())[:80],
        })
        self._f.flush()

    def close(self) -> None:
        if not self._f.closed:
            self._f.close()


@dataclass
class SectionResult:
    section: str
    deleted: int = 0
    would_delete: int = 0
    failed: int = 0
    passes: int = 0
    verified_clean: bool = False     # a reload found nothing old left
    more_may_remain: bool = False    # stopped by max_passes or max_deletes
    wrong_section: bool = False      # the browser wasn't on this section
    errors: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
class Cleaner:
    RETRIES_PER_ITEM = 3
    MAX_ERRORS_IN_A_ROW = 5

    def __init__(self, page: VoicePage, cutoff: dt.date, log: CsvLog,
                 max_deletes: int = 0, max_passes: int = 6, delay: float = 0.3,
                 verbose: bool = False, today: Optional[dt.date] = None,
                 say: Callable[[str], None] = lambda m: print(m, flush=True),
                 sleep: Callable[[float], None] = time.sleep):
        self.page = page
        self.cutoff = cutoff
        self.log = log
        self.max_deletes = max_deletes or 0
        self.max_passes = max(1, max_passes)
        self.delay = delay
        self.verbose = verbose
        self.today = today or dt.date.today()
        self.say = say
        self.sleep = sleep
        self.total_deleted = 0

    # -- helpers --------------------------------------------------------------
    def _cap_reached(self) -> bool:
        return bool(self.max_deletes) and self.total_deleted >= self.max_deletes

    def _check_section(self, section: str) -> None:
        here = self.page.current_section()
        if here != section:
            raise SectionSwitchError(
                f"expected the {section} list but the browser is on "
                f"{here or 'an unknown page'}")

    def open_section(self, section: str) -> bool:
        """Open a section with a real page load, and make sure we got there."""
        has_list = False
        for _ in range(2):
            has_list = self.page.open(section)
            if self.page.current_section() == section:
                return has_list
        self._check_section(section)    # raises with a clear message
        return has_list                 # pragma: no cover

    def _old_rows_visible(self, skip: Set[str]) -> List[Dict[str, str]]:
        return [r for r in self.page.rows()
                if r.get("key") and r["key"] not in skip
                and is_older_than(r.get("text", ""), self.cutoff, self.today)]

    def _find_next_old(self, skip: Set[str]) -> Optional[Dict[str, str]]:
        """Scroll from the top until an old row is drawn on screen."""
        at_bottom = self.page.scroll(to_top=True)
        while True:
            rows = self._old_rows_visible(skip)
            if rows:
                return rows[0]
            if at_bottom:
                return None
            at_bottom = self.page.scroll()

    # -- dry run --------------------------------------------------------------
    def dry_run_section(self, section: str) -> SectionResult:
        res = SectionResult(section, passes=1)
        try:
            if not self.open_section(section):
                self.say(f"[{section}] nothing to scan (empty list)")
                return res
        except SectionSwitchError as exc:
            res.wrong_section = True
            res.errors.append(str(exc))
            self.say(f"[{section}] STOPPED: {exc}")
            return res
        seen: Dict[str, str] = {}
        at_bottom = self.page.scroll(to_top=True)
        while True:
            for r in self.page.rows():
                if r.get("key") and r["key"] not in seen:
                    seen[r["key"]] = r.get("text", "")
            if at_bottom:
                break
            at_bottom = self.page.scroll()
        for text in seen.values():
            if is_older_than(text, self.cutoff, self.today):
                res.would_delete += 1
                self.log.write(section, "would_delete", text, self.today)
        self.say(f"[{section}] {len(seen)} items loaded, {res.would_delete} dated "
                 f"before {self.cutoff}. Voice shows more older items as you "
                 f"delete, so the real number can be higher.")
        return res

    # -- live run -------------------------------------------------------------
    def clean_section(self, section: str) -> SectionResult:
        res = SectionResult(section)
        try:
            has_list = self.open_section(section)
        except SectionSwitchError as exc:
            res.wrong_section = True
            res.errors.append(str(exc))
            self.say(f"[{section}] STOPPED, nothing deleted here: {exc}")
            return res
        res.passes = 1
        if not has_list:
            self.say(f"[{section}] nothing to clean (empty list)")
            res.verified_clean = True
            return res

        failures: Dict[str, int] = {}
        skip: Set[str] = set()
        errors_in_a_row = 0
        started = time.monotonic()

        while True:
            if self._cap_reached():
                res.more_may_remain = True
                self.say(f"[{section}] reached max_deletes ({self.max_deletes}), stopping")
                break

            row = self._find_next_old(skip)
            if row is None:
                # Voice only shows older items after a real reload, so reload
                # and look again. A reload that finds nothing old is our proof
                # that the section is clean.
                if res.passes >= self.max_passes:
                    res.more_may_remain = True
                    self.say(f"[{section}] stopped after {res.passes} passes "
                             f"(max_passes). Run again to catch anything left.")
                    break
                res.passes += 1
                try:
                    has_list = self.open_section(section)
                except SectionSwitchError as exc:
                    res.wrong_section = True
                    res.errors.append(str(exc))
                    self.say(f"[{section}] STOPPED: {exc}")
                    break
                skip = {k for k, n in failures.items() if n >= self.RETRIES_PER_ITEM}
                if not has_list or self._find_next_old(skip) is None:
                    # Clean, apart from any items we had to skip.
                    res.verified_clean = not skip
                    break
                self.say(f"[{section}] pass {res.passes}: the reload showed more older items")
                continue

            key, text = row["key"], row.get("text", "")
            try:
                self._check_section(section)
                self.page.delete(key)
            except SectionSwitchError as exc:
                res.wrong_section = True
                res.errors.append(str(exc))
                self.say(f"[{section}] STOPPED: {exc}")
                break
            except Exception as exc:  # noqa: BLE001 - any page failure
                failures[key] = failures.get(key, 0) + 1
                errors_in_a_row += 1
                first_line = (str(exc).splitlines() or [""])[0][:120]
                msg = f"{type(exc).__name__}: {first_line}"
                res.errors.append(msg)
                if failures[key] >= self.RETRIES_PER_ITEM:
                    skip.add(key)
                    res.failed += 1
                    self.log.write(section, "failed", text, self.today)
                    self.say(f"[{section}] skipping one item after "
                             f"{self.RETRIES_PER_ITEM} tries: {msg}")
                self.page.dismiss()
                if errors_in_a_row >= self.MAX_ERRORS_IN_A_ROW:
                    self.say(f"[{section}] {self.MAX_ERRORS_IN_A_ROW} errors in a row, "
                             "stopping this section. Google may have changed the "
                             "Voice page; see 'When it stops working' in the README.")
                    res.more_may_remain = True
                    break
                continue

            errors_in_a_row = 0
            res.deleted += 1
            self.total_deleted += 1
            self.log.write(section, "deleted", text, self.today)
            if self.verbose or res.deleted % 25 == 0:
                mins = max((time.monotonic() - started) / 60, 1e-6)
                self.say(f"[{section}] deleted {res.deleted} "
                         f"(about {res.deleted / mins:.0f} a minute)")
            if self.delay:
                self.sleep(self.delay)

        note = ("checked with a reload: nothing older is left" if res.verified_clean
                else "older items may remain")
        self.say(f"[{section}] done: {res.deleted} deleted, {res.failed} skipped, "
                 f"{res.passes} pass(es), {note}")
        return res
