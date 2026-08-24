"""환경 점검 (스펙 §3.1 doctor, 2차 요구사항 §28).

음악 생성 작업(크레딧 소모) 없이 환경을 검사한다. 검사 과정에서
디렉터리와 SQLite 스키마가 프로비저닝될 수 있다. 민감정보를 출력하지 않는다.

§28 점검 항목 대응:
  runtime(런타임 버전) · playwright_browser · profile_dir · output_dir ·
  sqlite · suno_reachable · login_state(추정) · locator_catalog · mcp_stdio.
  "Credential Manager 접근"은 CredentialStore가 아직 없어(§8.2는 Suno가 직접
  ID·PW 로그인을 제공할 때만 활성화하는 선택 기능) 점검 대상이 없다.
"""

import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.core import __version__
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import SunoBrowserError
from suno_browser_agent.core.security import mask_text
from suno_browser_agent.persistence.database import connect

SUNO_HOME_URL = "https://suno.com/"
NETWORK_TIMEOUT_SECONDS = 5.0
MIN_PYTHON = (3, 12)

# Chromium 영속 프로필의 쿠키 저장소 후보 (버전에 따라 위치가 다르다).
_COOKIE_PATHS = (("Default", "Network", "Cookies"), ("Default", "Cookies"))


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def _check_runtime() -> CheckResult:
    ok = sys.version_info >= MIN_PYTHON
    required = ".".join(str(p) for p in MIN_PYTHON)
    detail = f"Python {platform.python_version()} / my-suno-agent {__version__}"
    return CheckResult("runtime", ok, detail if ok else f"{detail} (>= {required} 필요)")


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

        ok = Path(path).exists()
        return CheckResult("playwright_browser", ok, path if ok else "미설치")
    except Exception as e:  # noqa: BLE001
        return CheckResult("playwright_browser", False, str(e))


def _check_mcp_stdio(settings: Settings) -> CheckResult:
    """stdio MCP 서버를 조립할 수 있는지 본다 (기동하지 않는다).

    서버 실조립(`build_server(settings)`)은 재시작 복구를 수반해 Job 상태를
    바꾸므로 doctor에서는 부작용 없는 분기만 태운다. 도구 등록 코드는 실제로
    실행되지만 세션 서비스를 호출하지 않으므로 브라우저는 뜨지 않는다.
    """
    try:
        from suno_browser_agent.application.session_service import BrowserSessionService
        from suno_browser_agent.browser.runtime import BrowserRuntime
        from suno_browser_agent.core.server import build_server
        from suno_browser_agent.persistence.repositories import JobRepository

        conn = connect(settings.db_path)
        try:
            sessions = BrowserSessionService(
                BrowserRuntime(settings),
                LocatorCatalog.default(),
                repo=JobRepository(conn),
            )
            build_server(settings, sessions=sessions)
        finally:
            conn.close()
        return CheckResult(
            "mcp_stdio", True, f"transport={settings.mcp_transport} 조립 가능"
        )
    except Exception as e:  # noqa: BLE001 - doctor는 크래시 대신 실패를 보고한다
        return CheckResult("mcp_stdio", False, str(e))


def _http_status(url: str, timeout: float) -> int:
    request = Request(
        url, method="GET", headers={"User-Agent": f"my-suno-agent/{__version__}"}
    )
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - 고정 https URL
        return response.status


def _check_suno_reachable(timeout: float) -> CheckResult:
    try:
        status = _http_status(SUNO_HOME_URL, timeout)
    except HTTPError as e:
        # 응답이 왔으면 도달 자체는 된 것 — 상태 코드만 보고한다.
        return CheckResult("suno_reachable", True, f"HTTP {e.code}")
    except (URLError, OSError) as e:
        return CheckResult("suno_reachable", False, mask_text(str(e)))
    return CheckResult("suno_reachable", status < 500, f"HTTP {status}")


def _check_login_state(profile_dir: Path) -> CheckResult:
    """브라우저를 기동하지 않고 프로필의 세션 흔적만으로 추정한다 (§28)."""
    for parts in _COOKIE_PATHS:
        cookie_store = profile_dir.joinpath(*parts)
        if cookie_store.is_file() and cookie_store.stat().st_size > 0:
            return CheckResult(
                "login_state",
                True,
                "세션 흔적 있음 (추정). 만료 여부는 브라우저를 열어야 확인된다",
            )
    return CheckResult(
        "login_state", False, "세션 흔적 없음 (추정). 최초 로그인 필요"
    )


def run_checks(
    settings: Settings, network_timeout: float = NETWORK_TIMEOUT_SECONDS
) -> list[CheckResult]:
    return [
        _check_runtime(),
        _check_dir("app_data_dir", settings.app_data_dir),
        _check_dir("output_dir", settings.output_dir),
        _check_sqlite(settings.db_path),
        _check_catalog(),
        _check_playwright(),
        _check_dir("profile_dir", settings.profile_dir),
        _check_mcp_stdio(settings),
        _check_suno_reachable(network_timeout),
        _check_login_state(settings.profile_dir),
    ]
