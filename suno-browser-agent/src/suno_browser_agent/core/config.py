"""애플리케이션 설정 (2차 요구사항 §7). MVP 제약을 생성 시점에 강제한다."""

import os
from dataclasses import dataclass
from pathlib import Path

from suno_browser_agent.core.exceptions import ConfigurationError


@dataclass(frozen=True)
class Settings:
    app_data_dir: Path
    output_dir: Path
    browser_channel: str = "chromium"
    browser_headless: bool = False
    require_approval_before_create: bool = True
    max_concurrent_jobs: int = 1
    navigation_timeout_seconds: int = 60
    generation_timeout_seconds: int = 900
    download_timeout_seconds: int = 180
    diagnostic_screenshot_on_failure: bool = True
    mcp_transport: str = "stdio"

    def __post_init__(self):
        if self.browser_channel not in ("chromium", "msedge"):
            raise ConfigurationError(
                f"지원하지 않는 브라우저 채널: {self.browser_channel}"
            )
        if self.browser_headless:
            raise ConfigurationError("MVP에서는 headless 모드를 지원하지 않음")
        if self.max_concurrent_jobs != 1:
            raise ConfigurationError("MVP에서는 동시 작업 1개만 허용함")
        if self.mcp_transport != "stdio":
            raise ConfigurationError("MVP에서는 stdio transport만 지원함")

    @classmethod
    def default(cls) -> "Settings":
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        home = Path(os.environ.get("USERPROFILE", Path.home()))
        return cls(
            app_data_dir=local / "MySunoBrowserAgent",
            output_dir=home / "Music" / "MySuno",
        )

    @property
    def db_path(self) -> Path:
        return self.app_data_dir / "db" / "agent.sqlite3"

    @property
    def profile_dir(self) -> Path:
        return self.app_data_dir / "BrowserProfile"

    @property
    def log_dir(self) -> Path:
        return self.app_data_dir / "logs"

    @property
    def diagnostics_dir(self) -> Path:
        return self.app_data_dir / "diagnostics"


SUNO_CREATE_URL = "https://suno.com/create"
