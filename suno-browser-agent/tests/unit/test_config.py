from pathlib import Path

import pytest

from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import ConfigurationError


def make(tmp_path, **kwargs) -> Settings:
    return Settings(
        app_data_dir=tmp_path / "app", output_dir=tmp_path / "out", **kwargs
    )


def test_valid_defaults(tmp_path):
    s = make(tmp_path)
    assert s.browser_channel == "chromium"
    assert s.require_approval_before_create is True
    assert s.db_path == tmp_path / "app" / "db" / "agent.sqlite3"
    assert s.profile_dir == tmp_path / "app" / "BrowserProfile"
    assert s.log_dir == tmp_path / "app" / "logs"
    assert s.diagnostics_dir == tmp_path / "app" / "diagnostics"
    assert s.diagnostic_screenshot_on_failure is True


def test_headless_rejected_in_mvp(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, browser_headless=True)


def test_concurrency_must_be_one(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, max_concurrent_jobs=2)


def test_only_stdio_transport(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, mcp_transport="http")


def test_invalid_channel_rejected(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, browser_channel="firefox")


def test_default_paths_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    s = Settings.default()
    assert s.app_data_dir == tmp_path / "local" / "MySunoBrowserAgent"
    assert s.output_dir == tmp_path / "home" / "Music" / "MySuno"
