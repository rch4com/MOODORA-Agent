from dataclasses import dataclass

from application.session_service import BrowserSessionService, NullSessionService
from browser.locator_catalog import LocatorCatalog
from tools.session_tools import get_session_status, open_browser


@dataclass
class FakeProbeResult:
    logged_in: str
    user_action_reason: str | None


class FakeRuntime:
    def __init__(self, running: bool = False, locked: bool = False):
        self._running = running
        self._locked = locked
        self.started = False

    @property
    def running(self) -> bool:
        return self._running

    def profile_locked_by_other(self) -> bool:
        return self._locked

    async def start(self):
        self._running = True
        self.started = True

    async def page(self):
        raise AssertionError("이 테스트 경로에서는 page()가 호출되면 안 됨")


async def test_status_when_not_running_reports_lock():
    service = BrowserSessionService(
        FakeRuntime(running=False, locked=True), LocatorCatalog.default()
    )
    status = await service.status()
    assert status.browser_running is False
    assert status.logged_in == "unknown"
    assert status.profile_locked is True
    assert status.requires_user_action is False


async def test_null_session_service_open_browser():
    service = NullSessionService()
    status = await service.open_browser()
    assert status.browser_running is False


async def test_open_browser_tool_envelope_success():
    body = await open_browser(NullSessionService())
    assert body["success"] is True
    assert body["tool"] == "suno_open_browser"
    assert body["data"]["browser_running"] is False


async def test_tool_wraps_browser_errors_in_envelope():
    from core.exceptions import BrowserLaunchError

    class ExplodingService:
        async def status(self):
            raise BrowserLaunchError("chromium missing")

        async def open_browser(self):
            raise BrowserLaunchError("chromium missing")

    body = await get_session_status(ExplodingService())
    assert body["success"] is False
    assert body["error"]["code"] == "BROWSER_LAUNCH"
    body2 = await open_browser(ExplodingService())
    assert body2["success"] is False
    assert body2["tool"] == "suno_open_browser"
