"""End-to-end test of the Playwright driver against tests/fake_voice.html.

Needs Playwright and its Chromium:
    pip install -e ".[dev]"
    python -m playwright install chromium
Skipped when either is missing. No Google account is used: every request to
voice.google.com is answered with the fake page.
"""
import datetime as dt
import json
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from gvoice_cleanup.browser import PlaywrightVoicePage  # noqa: E402
from gvoice_cleanup.cleaner import Cleaner, CsvLog  # noqa: E402

HTML = (Path(__file__).parent / "fake_voice.html").read_text(encoding="utf-8")
TODAY = dt.date(2026, 12, 9)
CUTOFF = dt.date(2026, 11, 8)


def seed_script(data, misroute=None, batch=6):
    seed = {f"fake:{s}": json.dumps([{"key": k, "text": t} for k, t in rows])
            for s, rows in data.items()}
    return (
        f"window.FAKE_BATCH = {batch};"
        f"window.FAKE_MISROUTE = {json.dumps(misroute or {})};"
        "if (!localStorage.getItem('fake:seeded')) {"
        f"  const seed = {json.dumps(seed)};"
        "  for (const k in seed) localStorage.setItem(k, seed[k]);"
        "  localStorage.setItem('fake:seeded', '1');"
        "}"
    )


@pytest.fixture
def browser_ctx():
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # browser not installed
            pytest.skip(f"Playwright Chromium not available: {exc}")
        ctx = browser.new_context()
        ctx.route("https://voice.google.com/**",
                  lambda route: route.fulfill(status=200, content_type="text/html",
                                              body=HTML))
        yield ctx
        browser.close()


def stored(page, section):
    return json.loads(page.evaluate(f"localStorage.getItem('fake:{section}')") or "[]")


def run(ctx, tmp_path, section, data, misroute=None):
    ctx.add_init_script(seed_script(data, misroute))
    page = ctx.new_page()
    voice = PlaywrightVoicePage(page, 0, load_timeout_ms=3000)
    log = CsvLog(tmp_path / "log.csv")
    cleaner = Cleaner(voice, CUTOFF, log, delay=0, today=TODAY, say=lambda m: None)
    res = cleaner.clean_section(section)
    log.close()
    return page, res


def test_deletes_old_items_across_reloads(browser_ctx, tmp_path):
    new = [("n1", "Ann\n2:57 PM"), ("n2", "Bo\nDec 8, 1:00 PM")]
    old = [(f"o{i}", f"Caller {i}\nOct {i + 1}, 2026") for i in range(10)]
    page, res = run(browser_ctx, tmp_path, "voicemail", {"voicemail": new + old})
    left = [it["key"] for it in stored(page, "voicemail")]
    assert left == ["n1", "n2"]
    assert res.deleted == 10
    assert res.passes >= 3          # batch of 6 means several reloads
    assert res.verified_clean


def test_wrong_section_is_caught(browser_ctx, tmp_path):
    old = [(f"o{i}", f"Caller {i}\nOct {i + 1}, 2026") for i in range(3)]
    page, res = run(browser_ctx, tmp_path, "spam",
                    {"spam": old, "messages": old}, misroute={"spam": "messages"})
    assert res.wrong_section
    assert res.deleted == 0
    assert len(stored(page, "messages")) == 3


def test_empty_section(browser_ctx, tmp_path):
    page, res = run(browser_ctx, tmp_path, "spam", {"spam": []})
    assert res.deleted == 0 and res.verified_clean
