import pytest

from gvoice_cleanup.cli import main
from gvoice_cleanup.config import (EXAMPLE_CONFIG, ConfigError, Settings,
                                   build_settings, find_config, read_config_file)


def write(tmp_path, text, name="gvoice-cleanup.toml"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_defaults():
    s = build_settings(None, {})
    assert s.days_to_keep == 31
    assert s.sections == ["voicemail", "messages", "spam"]
    assert s.max_deletes == 0


def test_example_config_matches_defaults(tmp_path):
    p = write(tmp_path, EXAMPLE_CONFIG)
    s = build_settings(p, {})
    d = Settings()
    assert s.days_to_keep == d.days_to_keep and s.sections == d.sections
    assert s.max_passes == d.max_passes and s.headless is False


def test_file_then_command_line(tmp_path):
    p = write(tmp_path, 'days_to_keep = 90\nsections = ["spam"]\nmax_deletes = 10\n')
    s = build_settings(p, {"days_to_keep": 7, "sections": None})
    assert s.days_to_keep == 7          # command line wins
    assert s.sections == ["spam"]       # file value kept when option not given
    assert s.max_deletes == 10


def test_comma_list_from_command_line():
    s = build_settings(None, {"sections": "spam, voicemail"})
    assert s.sections == ["voicemail", "spam"]


def test_paths_in_file_are_relative_to_the_file(tmp_path):
    sub = tmp_path / "conf"
    sub.mkdir()
    p = write(sub, 'profile_dir = "./profile"\nlog_dir = "logs"\n')
    s = build_settings(p, {})
    assert s.profile_dir == str((sub / "profile").resolve())
    assert s.log_dir == str((sub / "logs").resolve())


@pytest.mark.parametrize("text", [
    "days_to_keep = 0\n",
    'sections = ["voicemail", "faxes"]\n',
    "dayz_to_keep = 30\n",          # misspelled setting
    'browser = "firefox"\n',
    "max_deletes = -1\n",
    "days_to_keep = \n",            # broken TOML
])
def test_bad_settings_are_rejected(tmp_path, text):
    p = write(tmp_path, text)
    with pytest.raises(ConfigError):
        build_settings(p, {})


def test_find_config_order(tmp_path, monkeypatch):
    monkeypatch.delenv("GVOICE_CLEANUP_CONFIG", raising=False)
    assert find_config(None, cwd=tmp_path) is None
    local = write(tmp_path, "days_to_keep = 5\n")
    assert find_config(None, cwd=tmp_path) == local.resolve()
    other = write(tmp_path, "days_to_keep = 6\n", name="other.toml")
    monkeypatch.setenv("GVOICE_CLEANUP_CONFIG", str(other))
    assert find_config(None, cwd=tmp_path) == other.resolve()
    assert find_config(str(local), cwd=tmp_path) == local.resolve()
    with pytest.raises(ConfigError):
        find_config(str(tmp_path / "missing.toml"))


def test_init_and_show_config(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GVOICE_CLEANUP_CONFIG", raising=False)
    assert main(["init"]) == 0
    assert read_config_file(tmp_path / "gvoice-cleanup.toml")["days_to_keep"] == 31
    assert main(["init"]) == 2                       # won't overwrite
    assert main(["show-config", "--profile", "p"]) == 0
    out = capsys.readouterr().out
    assert "days_to_keep = 31" in out and "gvoice-cleanup.toml" in out


def test_bad_config_gives_friendly_exit(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    write(tmp_path, "days_to_keep = 0\n")
    assert main(["run", "--dry-run"]) == 2
    assert "Settings problem" in capsys.readouterr().err


def test_run_without_login_stops_early(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GVOICE_CLEANUP_CONFIG", raising=False)
    assert main(["run", "--dry-run", "--profile", str(tmp_path / "nope")]) == 2
    assert "login" in capsys.readouterr().err
