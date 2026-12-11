"""Settings: built-in defaults < config file < command-line options."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, List, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

SECTIONS = ("voicemail", "messages", "spam")
DEFAULT_CONFIG_NAME = "gvoice-cleanup.toml"
CONFIG_ENV_VAR = "GVOICE_CLEANUP_CONFIG"

# Settings whose values are folder or file paths. In a config file they are
# read relative to the config file's own folder, so a scheduled run works no
# matter which folder it starts in.
_PATH_KEYS = ("profile_dir", "log_dir", "chrome_path")


class ConfigError(Exception):
    """A setting is missing, misspelled or out of range."""


@dataclass
class Settings:
    days_to_keep: int = 31
    sections: List[str] = field(default_factory=lambda: list(SECTIONS))
    profile_dir: str = "./chrome-profile"
    account_index: int = 0
    account_email: str = ""
    max_deletes: int = 0          # 0 = no limit
    max_passes: int = 6
    delay_seconds: float = 0.3
    log_dir: str = "./logs"
    browser: str = "chrome"       # "chrome" (installed Chrome) or "chromium"
    chrome_path: str = ""
    headless: bool = False

    def validate(self) -> "Settings":
        if not isinstance(self.days_to_keep, int) or self.days_to_keep < 1:
            raise ConfigError("days_to_keep must be a whole number, 1 or more")
        if isinstance(self.sections, str):
            self.sections = [s for s in self.sections.split(",")]
        self.sections = [str(s).strip().lower() for s in self.sections if str(s).strip()]
        if not self.sections:
            raise ConfigError(f"sections can't be empty; choose from {', '.join(SECTIONS)}")
        bad = [s for s in self.sections if s not in SECTIONS]
        if bad:
            raise ConfigError(f"unknown section(s): {', '.join(bad)}; "
                              f"choose from {', '.join(SECTIONS)}")
        # Keep Voice's own order and drop repeats.
        self.sections = [s for s in SECTIONS if s in self.sections]
        if not isinstance(self.account_index, int) or self.account_index < 0:
            raise ConfigError("account_index must be 0 or more")
        if not isinstance(self.max_deletes, int) or self.max_deletes < 0:
            raise ConfigError("max_deletes must be 0 (no limit) or more")
        if not isinstance(self.max_passes, int) or self.max_passes < 1:
            raise ConfigError("max_passes must be 1 or more")
        if not isinstance(self.delay_seconds, (int, float)) or self.delay_seconds < 0:
            raise ConfigError("delay_seconds must be 0 or more")
        if self.browser not in ("chrome", "chromium"):
            raise ConfigError('browser must be "chrome" or "chromium"')
        self.account_email = (self.account_email or "").strip()
        return self


def find_config(explicit: Optional[str], cwd: Optional[Path] = None) -> Optional[Path]:
    """Which config file to use: --config, then $GVOICE_CLEANUP_CONFIG,
    then ./gvoice-cleanup.toml if it exists. None means defaults only."""
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_file():
            raise ConfigError(f"config file not found: {p}")
        return p.resolve()
    env = os.environ.get(CONFIG_ENV_VAR)
    if env:
        p = Path(env).expanduser()
        if not p.is_file():
            raise ConfigError(f"config file from {CONFIG_ENV_VAR} not found: {p}")
        return p.resolve()
    p = (cwd or Path.cwd()) / DEFAULT_CONFIG_NAME
    return p.resolve() if p.is_file() else None


def read_config_file(path: Path) -> Dict[str, Any]:
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: {exc}") from None
    known = {f.name for f in fields(Settings)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ConfigError(f"{path}: unknown setting(s): {', '.join(unknown)}")
    base = path.parent
    for key in _PATH_KEYS:
        val = data.get(key)
        if isinstance(val, str) and val and not Path(val).expanduser().is_absolute():
            data[key] = str((base / val).resolve())
        elif isinstance(val, str) and val:
            data[key] = str(Path(val).expanduser())
    return data


def build_settings(config_path: Optional[Path], overrides: Dict[str, Any]) -> Settings:
    """Defaults, then the config file, then any command-line value that was given."""
    s = Settings()
    if config_path:
        for k, v in read_config_file(config_path).items():
            setattr(s, k, v)
    for k, v in overrides.items():
        if v is None:
            continue
        if k in _PATH_KEYS and isinstance(v, str) and v:
            v = str(Path(v).expanduser().resolve())
        setattr(s, k, v)
    return s.validate()


EXAMPLE_CONFIG = '''\
# gvoice-cleanup settings.
# Anything you leave out uses the default shown here.
# Command-line options (for example --days 60) override this file.
# Relative paths are read from the folder this file is in.

# Delete items older than this many days. Everything newer is kept.
days_to_keep = 31

# Which parts of Google Voice to clean. Remove any you want left alone.
sections = ["voicemail", "messages", "spam"]

# The folder that holds this tool's own Chrome profile, where your Google
# sign-in is saved after "gvoice-cleanup login". This folder IS your
# credential: keep it private and never share or upload it.
profile_dir = "./chrome-profile"

# Optional safety check: the Google account that owns your Voice number.
# If set, the tool stops before deleting anything when a different account
# is signed in.
account_email = ""

# Which signed-in Google account to use: the N in voice.google.com/u/N/.
# Leave at 0 unless you are signed in to several accounts in the profile.
account_index = 0

# Stop after deleting this many items in total. 0 means no limit.
# A small number like 25 is a good way to try it out.
max_deletes = 0

# Voice only shows older items after the page is reloaded, so the tool
# reloads and makes another pass until nothing old is left, up to this
# many passes per section.
max_passes = 6

# Seconds to wait between deletions.
delay_seconds = 0.3

# Where the CSV logs go. Logs list the names and numbers of deleted items,
# so keep them private too.
log_dir = "./logs"

# "chrome" uses your installed Google Chrome. "chromium" uses Playwright's
# own browser (run "python -m playwright install chromium" first).
browser = "chrome"

# Only needed if "gvoice-cleanup login" can't find Chrome by itself.
chrome_path = ""

# true runs with no visible window. Google often refuses this, so leave it
# false unless you've tested it.
headless = false
'''
