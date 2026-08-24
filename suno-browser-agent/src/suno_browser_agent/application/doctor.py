"""환경 점검 (스펙 §3.1 doctor).

음악 생성 작업(크레딧 소모) 없이 환경을 검사한다. 검사 과정에서
디렉터리와 SQLite 스키마가 프로비저닝될 수 있다. 민감정보를 출력하지 않는다.
"""

from dataclasses import dataclass
from pathlib import Path

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import SunoBrowserError
from suno_browser_agent.persistence.database import connect


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def _check_dir(name: str, path: Path) -> CheckResult:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return CheckResult(name, True, str(path))
    except OSError as e:
        return CheckResult(name, False, f"{path}: {e}")


def _check_sqlite(db_path: Path) -> CheckResult:
    try:
        conn = connect(db_path)
        conn.execute("SELECT 1")
        conn.close()
        return CheckResult("sqlite", True, str(db_path))
    except Exception as e:  # noqa: BLE001 - 점검 결과로 보고
        return CheckResult("sqlite", False, str(e))


def _check_catalog() -> CheckResult:
    try:
        catalog = LocatorCatalog.default()
        return CheckResult("locator_catalog", True, catalog.version)
    except SunoBrowserError as e:
        return CheckResult("locator_catalog", False, e.code)
    except Exception as e:  # noqa: BLE001 - doctor는 크래시 대신 실패 결과를 보고한다
        return CheckResult("locator_catalog", False, str(e))


def _check_playwright() -> CheckResult:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            path = pw.chromium.executable_path
        from pathlib import Path

        ok = Path(path).exists()
        return CheckResult("playwright_browser", ok, path if ok else "미설치")
    except Exception as e:  # noqa: BLE001
        return CheckResult("playwright_browser", False, str(e))


def run_checks(settings: Settings) -> list[CheckResult]:
    return [
        _check_dir("app_data_dir", settings.app_data_dir),
        _check_dir("output_dir", settings.output_dir),
        _check_sqlite(settings.db_path),
        _check_catalog(),
        _check_playwright(),
        _check_dir("profile_dir", settings.profile_dir),
    ]
