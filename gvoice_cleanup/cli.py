"""Command line: gvoice-cleanup init | login | run | show-config."""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from . import __version__
from .config import (DEFAULT_CONFIG_NAME, EXAMPLE_CONFIG, ConfigError,
                     Settings, build_settings, find_config)

EXIT_OK = 0
EXIT_CANCELLED = 1
EXIT_USAGE = 2
EXIT_NOT_SIGNED_IN = 3
EXIT_SOME_SKIPPED = 4
EXIT_WRONG_SECTION = 5


def _settings(args, **overrides) -> Settings:
    path = find_config(getattr(args, "config", None))
    common = {"profile_dir": getattr(args, "profile", None)}
    s = build_settings(path, {**common, **overrides})
    s._config_path = path  # type: ignore[attr-defined]
    return s


# ---------------------------------------------------------------------------
def cmd_init(args) -> int:
    path = Path(args.path or DEFAULT_CONFIG_NAME)
    if path.exists() and not args.force:
        print(f"{path} already exists. Use --force to replace it.", file=sys.stderr)
        return EXIT_USAGE
    path.write_text(EXAMPLE_CONFIG, encoding="utf-8")
    print(f"Wrote {path.resolve()}")
    print("Open it in a text editor to change days_to_keep and the other settings.")
    print("Next step:  gvoice-cleanup login")
    return EXIT_OK


def cmd_show_config(args) -> int:
    s = _settings(args)
    src = getattr(s, "_config_path", None)
    print(f"# config file: {src or '(none found, using defaults)'}")
    for k, v in asdict(s).items():
        print(f"{k} = {v!r}")
    return EXIT_OK


def cmd_login(args) -> int:
    """Open a normal (non-automated) Chrome on the tool's profile so you can sign in."""
    from .browser import find_chrome

    s = _settings(args, chrome_path=args.chrome_path)
    chrome = s.chrome_path or find_chrome()
    if not chrome:
        print("Couldn't find Google Chrome. Set chrome_path in the config file "
              "or pass --chrome-path.", file=sys.stderr)
        return EXIT_USAGE
    profile = Path(s.profile_dir)
    profile.mkdir(parents=True, exist_ok=True)
    who = s.account_email or "the Google account that owns your Voice number"
    print(f"Opening Chrome with this tool's own profile: {profile}")
    print(f"1. Sign in as {who}.")
    print("2. Check that voice.google.com shows your inbox.")
    print("3. Close that Chrome window, then come back here.")
    subprocess.run([chrome, f"--user-data-dir={profile}", "--no-first-run",
                    "https://voice.google.com/"])
    print("Done. Next step:  gvoice-cleanup run --dry-run")
    return EXIT_OK


def cmd_run(args) -> int:
    s = _settings(
        args,
        days_to_keep=args.days,
        sections=args.sections,
        account_index=args.account,
        account_email=args.account_email,
        max_deletes=args.max,
        max_passes=args.max_passes,
        delay_seconds=args.delay,
        log_dir=args.log_dir,
        headless=True if args.headless else None,
        browser="chromium" if args.chromium else None,
    )

    profile = Path(s.profile_dir)
    if not profile.exists():
        print(f"The profile folder {profile} doesn't exist yet. "
              "Run  gvoice-cleanup login  first.", file=sys.stderr)
        return EXIT_USAGE

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed. Run:  pip install playwright", file=sys.stderr)
        return EXIT_USAGE

    from .browser import CHROME_ARGS, PlaywrightVoicePage
    from .cleaner import Cleaner, CsvLog

    today = dt.date.today()
    cutoff = today - dt.timedelta(days=s.days_to_keep)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    log = CsvLog(Path(s.log_dir) / f"gvoice-cleanup-{stamp}.csv")

    mode = ("DRY RUN, nothing will be deleted" if args.dry_run
            else "LIVE, deletions are permanent")
    print(f"gvoice-cleanup {__version__}: {mode}")
    print(f"Keeping the last {s.days_to_keep} days. Items dated before {cutoff} go.")
    print(f"Sections: {', '.join(s.sections)}")
    print(f"Log: {log.path}")

    if not args.dry_run and not args.yes:
        try:
            answer = input("Type DELETE to continue: ").strip()
        except EOFError:
            answer = ""
        if answer != "DELETE":
            print("Cancelled. Nothing was deleted.")
            log.close()
            return EXIT_CANCELLED

    results = []
    with sync_playwright() as pw:
        if s.browser == "chrome" and s.chrome_path:
            launch = {"executable_path": s.chrome_path}
        elif s.browser == "chrome":
            launch = {"channel": "chrome"}
        else:
            launch = {}
        ctx = pw.chromium.launch_persistent_context(
            str(profile),
            **launch,
            headless=s.headless,
            args=CHROME_ARGS,
            viewport={"width": 1400, "height": 900},
        )
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            voice = PlaywrightVoicePage(page, s.account_index)
            if not voice.signed_in():
                print("This profile isn't signed in to Google Voice. Run  "
                      "gvoice-cleanup login  and sign in, then try again.", file=sys.stderr)
                return EXIT_NOT_SIGNED_IN
            if s.account_email:
                emails = voice.account_emails()
                if s.account_email.lower() not in emails:
                    shown = ", ".join(emails) or "no account email could be read"
                    print(f"Stopped before deleting anything: account_email is "
                          f"{s.account_email}, but Voice shows {shown}. Check "
                          "account_index, or sign in again with  gvoice-cleanup login.",
                          file=sys.stderr)
                    return EXIT_NOT_SIGNED_IN

            cleaner = Cleaner(voice, cutoff, log, max_deletes=s.max_deletes,
                              max_passes=s.max_passes, delay=s.delay_seconds,
                              verbose=args.verbose, today=today)
            try:
                for section in s.sections:
                    results.append(cleaner.dry_run_section(section) if args.dry_run
                                   else cleaner.clean_section(section))
            except KeyboardInterrupt:
                print("\nStopped by you. Everything deleted so far is in the log.")
        finally:
            ctx.close()
            log.close()

    print("\nSummary")
    for r in results:
        if args.dry_run:
            line = f"would delete {r.would_delete}"
        else:
            line = f"deleted {r.deleted}, skipped {r.failed}"
            line += ", clean" if r.verified_clean else ", older items may remain"
        if r.wrong_section:
            line += ", STOPPED (wrong page)"
        print(f"  {r.section:<10} {line}")
    print(f"Log: {log.path}")

    if any(r.wrong_section for r in results):
        return EXIT_WRONG_SECTION
    if any(r.failed for r in results):
        return EXIT_SOME_SKIPPED
    return EXIT_OK


# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", metavar="FILE",
                        help=f"settings file (default: ./{DEFAULT_CONFIG_NAME} if present)")
    common.add_argument("--profile", metavar="DIR",
                        help="this tool's Chrome profile folder (overrides profile_dir)")

    p = argparse.ArgumentParser(
        prog="gvoice-cleanup",
        description="Delete Google Voice voicemails, texts and spam older than N days.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    it = sub.add_parser("init", help="write a settings file to edit")
    it.add_argument("path", nargs="?", help=f"where to write it (default: ./{DEFAULT_CONFIG_NAME})")
    it.add_argument("--force", action="store_true", help="replace an existing file")
    it.set_defaults(func=cmd_init)

    sc = sub.add_parser("show-config", parents=[common],
                        help="print the settings a run would use")
    sc.set_defaults(func=cmd_show_config)

    lg = sub.add_parser("login", parents=[common], help="open Chrome so you can sign in once")
    lg.add_argument("--chrome-path", help="path to Chrome if it isn't found automatically")
    lg.set_defaults(func=cmd_login)

    rn = sub.add_parser("run", parents=[common],
                        help="scan (with --dry-run) or delete old items")
    rn.add_argument("--days", type=int, help="delete items older than this many days")
    rn.add_argument("--sections", help="comma-separated: voicemail,messages,spam")
    rn.add_argument("--dry-run", action="store_true",
                    help="only count and log what would be deleted")
    rn.add_argument("--yes", action="store_true",
                    help="skip the 'type DELETE' prompt (for scheduled runs)")
    rn.add_argument("--max", type=int, help="stop after this many deletions in total")
    rn.add_argument("--max-passes", type=int, help="reload-and-repeat passes per section")
    rn.add_argument("--account", type=int, help="Google account index, the N in /u/N/")
    rn.add_argument("--account-email", help="stop unless this account is signed in")
    rn.add_argument("--delay", type=float, help="seconds to pause between deletions")
    rn.add_argument("--log-dir", help="where CSV logs are written")
    rn.add_argument("--headless", action="store_true",
                    help="no visible window (Google may refuse this)")
    rn.add_argument("--chromium", action="store_true",
                    help="use Playwright's Chromium instead of installed Chrome")
    rn.add_argument("-v", "--verbose", action="store_true", help="print every deletion")
    rn.set_defaults(func=cmd_run)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(f"Settings problem: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
