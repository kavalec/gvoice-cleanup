"""The Playwright side: everything that depends on Google Voice's web page.

When Google changes the Voice web app, the SEL block below is usually the
only thing that needs fixing.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from .config import SECTIONS

BASE_URL = "https://voice.google.com/u/{account}/{section}"

SEL = {
    "viewport": "cdk-virtual-scroll-viewport",       # the scrolling list
    "item": "li.list-item",                           # one row in the list
    "item_key_attr": "data-store-key",                # stable id per row
    "item_click": "[role=button]",                    # clickable part of a row
    "more_options": '[aria-label="More options"]',    # the "⋮" menu on an open item
    "menu_item": "[role=menuitem]",
    "dialog": "mat-dialog-container, [role=dialog]",
}
DELETE_MENU_TEXT = "Delete"
CONFIRM_DIALOG_RE = re.compile(r"permanently delete", re.I)
CONFIRM_BUTTON_TEXT = "Delete"

# Chrome slows down pages in windows that are minimized or covered. In the
# first live run that cut the speed from about 12 deletions a minute to 2.
# These switches ask Chrome not to do that.
CHROME_ARGS = [
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
]

_JS_ROWS = """([itemSel, keyAttr]) =>
  [...document.querySelectorAll(itemSel)].map(li => ({
      key: li.getAttribute(keyAttr),
      text: li.innerText || ""
  }))"""

_JS_SCROLL = """([vpSel, dy, toTop]) => {
  const vp = document.querySelector(vpSel);
  if (!vp) return {exists: false, atBottom: true};
  if (toTop) vp.scrollTop = 0; else vp.scrollTop += dy;
  return {exists: true,
          atBottom: vp.scrollTop + vp.clientHeight >= vp.scrollHeight - 2};
}"""

_JS_CLICK_ROW = """([itemSel, keyAttr, clickSel, key]) => {
  const li = [...document.querySelectorAll(itemSel)]
      .find(l => l.getAttribute(keyAttr) === key);
  if (!li) return false;
  (li.querySelector(clickSel) || li).click();
  return true;
}"""

_JS_ROW_GONE = """([itemSel, keyAttr, key]) =>
  ![...document.querySelectorAll(itemSel)]
      .some(l => l.getAttribute(keyAttr) === key)"""

_JS_EMAILS = """() => {
  const re = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}/g;
  const found = new Set();
  for (const el of document.querySelectorAll('[aria-label]')) {
    for (const m of (el.getAttribute('aria-label') || '').matchAll(re)) found.add(m[0].toLowerCase());
  }
  return [...found];
}"""


def section_from_url(url: str) -> Optional[str]:
    """'https://voice.google.com/u/0/spam' -> 'spam'."""
    parts = [p for p in urlparse(url).path.split("/") if p]
    for p in reversed(parts):
        if p in SECTIONS:
            return p
    return None


def is_sign_in_page(url: str) -> bool:
    u = urlparse(url)
    return "accounts.google.com" in u.netloc or u.path.rstrip("/").endswith("/about")


def find_chrome() -> Optional[str]:
    """Best-effort location of the installed Google Chrome."""
    system = platform.system()
    candidates: List[str] = []
    if system == "Windows":
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                candidates.append(str(Path(base) / "Google/Chrome/Application/chrome.exe"))
    elif system == "Darwin":
        candidates.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    else:
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            p = shutil.which(name)
            if p:
                candidates.append(p)
    return next((c for c in candidates if Path(c).exists()), None)


class PlaywrightVoicePage:
    """Drives voice.google.com in a Playwright page. Implements VoicePage."""

    def __init__(self, page, account_index: int = 0, base_url: str = BASE_URL,
                 load_timeout_ms: int = 15000):
        self.page = page
        self.account_index = account_index
        self.base_url = base_url
        self.load_timeout_ms = load_timeout_ms

    def url_for(self, section: str) -> str:
        return self.base_url.format(account=self.account_index, section=section)

    # -- VoicePage ------------------------------------------------------------
    def open(self, section: str) -> bool:
        # page.goto is a full page load, not an in-app switch, which is what
        # makes Voice show items it hadn't loaded before.
        self.page.goto(self.url_for(section), wait_until="domcontentloaded")
        try:
            self.page.wait_for_selector(SEL["viewport"], timeout=self.load_timeout_ms)
        except Exception:
            return False          # empty section, or not signed in
        self.page.wait_for_timeout(1500)
        return True

    def current_section(self) -> Optional[str]:
        return section_from_url(self.page.url)

    def rows(self) -> List[Dict[str, str]]:
        return self.page.evaluate(_JS_ROWS, [SEL["item"], SEL["item_key_attr"]])

    def scroll(self, to_top: bool = False) -> bool:
        r = self.page.evaluate(_JS_SCROLL, [SEL["viewport"], 1000, to_top])
        self.page.wait_for_timeout(250)
        return bool(r["atBottom"])

    def delete(self, key: str) -> None:
        p = self.page
        if not p.evaluate(_JS_CLICK_ROW, [SEL["item"], SEL["item_key_attr"],
                                          SEL["item_click"], key]):
            raise RuntimeError("row disappeared before it could be opened")
        p.locator(SEL["more_options"]).first.click(timeout=8000)
        p.locator(SEL["menu_item"], has_text=DELETE_MENU_TEXT).first.click(timeout=5000)
        dialog = p.locator(SEL["dialog"]).filter(has_text=CONFIRM_DIALOG_RE).first
        dialog.wait_for(timeout=5000)
        dialog.get_by_role("button", name=CONFIRM_BUTTON_TEXT, exact=True).click()
        p.wait_for_function(_JS_ROW_GONE,
                            arg=[SEL["item"], SEL["item_key_attr"], key],
                            timeout=10000)

    def dismiss(self) -> None:
        try:
            self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(500)
        except Exception:
            pass

    # -- sign-in checks -------------------------------------------------------
    def signed_in(self) -> bool:
        self.page.goto(self.url_for("messages"), wait_until="domcontentloaded")
        self.page.wait_for_timeout(3000)
        return not is_sign_in_page(self.page.url)

    def account_emails(self) -> List[str]:
        """Email addresses Voice shows for the signed-in account (from the
        account button's label)."""
        try:
            return list(self.page.evaluate(_JS_EMAILS))
        except Exception:
            return []
