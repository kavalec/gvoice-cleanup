"""A pure-Python stand-in for the Google Voice page, used by test_cleaner.py.

It mimics the behaviour that matters for the delete loop:
- each section lists items newest first;
- only the first `batch` items are loaded per page load, and deleting does
  not load more (Voice only shows older items after a real reload);
- the list is drawn `window` rows at a time and must be scrolled.
"""
from typing import Dict, List, Optional, Tuple


class FakeVoice:
    def __init__(self, data: Dict[str, List[Tuple[str, str]]], batch: int = 8,
                 window: int = 3, flaky: Optional[Dict[str, int]] = None,
                 misroute: Optional[Dict[str, str]] = None):
        self.store = {s: list(items) for s, items in data.items()}
        self.batch = batch
        self.window = window
        self.flaky = dict(flaky or {})          # key -> failures before it works
        self.misroute = dict(misroute or {})    # asked-for section -> where we land
        self.cur: Optional[str] = None
        self.loaded: List[Tuple[str, str]] = []
        self.pos = 0
        self.opens: List[str] = []
        self.deleted: List[Tuple[str, str]] = []  # (section, key)
        self.dismissed = 0

    # VoicePage interface ----------------------------------------------------
    def open(self, section):
        self.opens.append(section)
        self.cur = self.misroute.get(section, section)
        self.loaded = list(self.store.get(self.cur, []))[: self.batch]
        self.pos = 0
        return bool(self.loaded)

    def current_section(self):
        return self.cur

    def rows(self):
        return [{"key": k, "text": t} for k, t in self.loaded[self.pos:self.pos + self.window]]

    def scroll(self, to_top=False):
        if to_top:
            self.pos = 0
        elif self.pos + self.window < len(self.loaded):
            self.pos += self.window
        return self.pos + self.window >= len(self.loaded)

    def delete(self, key):
        if self.flaky.get(key, 0) > 0:
            self.flaky[key] -= 1
            raise RuntimeError(f"timed out on {key}")
        self.loaded = [r for r in self.loaded if r[0] != key]
        self.store[self.cur] = [r for r in self.store[self.cur] if r[0] != key]
        self.deleted.append((self.cur, key))
        if self.pos >= len(self.loaded):
            self.pos = max(0, len(self.loaded) - self.window)

    def dismiss(self):
        self.dismissed += 1


def items(prefix: str, dates: List[str]) -> List[Tuple[str, str]]:
    return [(f"{prefix}{i}", f"Caller {i}\n{d}") for i, d in enumerate(dates)]
