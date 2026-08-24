from dataclasses import dataclass

from suno_browser_agent.application.session_service import BrowserSessionService, NullSessionService
from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.tools.session_tools import get_session_status, open_browser


@dataclass
class FakeProbeResult:
    logged_in: str
    user_action_reason: str | None


class FakeRuntime:
    def __init__(self, running: bool = False, locked: bool = False):
        self._running = running
        self._locked = locked
        self.started = False
        self.interaction_lock = asyncio.Lock()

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
    from suno_browser_agent.core.exceptions import BrowserLaunchError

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


import asyncio

from suno_browser_agent.browser.locator_catalog import LocatorCatalog


class SlowRuntime:
    def __init__(self):
        self.active = 0
        self.max_active = 0
        self._running = False
        self.interaction_lock = asyncio.Lock()

    @property
    def running(self):
        return self._running

    def profile_locked_by_other(self):
        return False

    async def start(self):
        self._running = True

    async def page(self):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0.02)
        self.active -= 1
        return None


async def test_service_calls_are_serialized(monkeypatch):
    import suno_browser_agent.application.session_service as ss
    from suno_browser_agent.browser.pages.login_page import SessionProbe

    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    async def fake_detect(page, catalog):
        return {"models": [], "modes": [], "options": {}, "catalog_version": "x"}

    async def fake_goto(page, url):
        return None

    monkeypatch.setattr(ss, "probe", fake_probe)
    monkeypatch.setattr(ss, "detect", fake_detect)
    monkeypatch.setattr(ss, "goto", fake_goto)
    runtime = SlowRuntime()
    service = ss.BrowserSessionService(runtime, LocatorCatalog.default())
    # detect를 먼저 시작해야 구 구현의 "락 밖 page() 접근"이
    # 뒤따르는 open_browser의 락 내 page()와 실제로 겹친다 (RED 성립 조건).
    await asyncio.gather(service.detect_capabilities(), service.open_browser())
    assert runtime.max_active == 1


def _busy_repo(tmp_path):
    from suno_browser_agent.application.job_service import JobService
    from suno_browser_agent.core.types import JobState, JobType
    from suno_browser_agent.persistence.database import connect
    from suno_browser_agent.persistence.repositories import JobRepository

    repo = JobRepository(connect(tmp_path / "busy.sqlite3"))
    svc = JobService(repo, app_version="0.1.0", catalog_version="2026.07.1")
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    for state in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN,
        JobState.NAVIGATING, JobState.FILLING_FORM,
    ):
        svc.transition(job, state)
    return repo


async def _open_with(monkeypatch, runtime, repo):
    import suno_browser_agent.application.session_service as ss
    from suno_browser_agent.browser.pages.login_page import SessionProbe

    calls = {"goto": 0}

    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    async def fake_goto(page, url):
        calls["goto"] += 1

    monkeypatch.setattr(ss, "probe", fake_probe)
    monkeypatch.setattr(ss, "goto", fake_goto)
    service = ss.BrowserSessionService(
        runtime, LocatorCatalog.default(), repo=repo
    )
    await service.open_browser()
    return calls


async def test_open_browser_skips_goto_when_job_busy(monkeypatch, tmp_path):
    calls = await _open_with(monkeypatch, SlowRuntime(), _busy_repo(tmp_path))
    assert calls["goto"] == 0


async def test_open_browser_navigates_when_idle(monkeypatch, tmp_path):
    calls = await _open_with(monkeypatch, SlowRuntime(), None)
    assert calls["goto"] == 1


async def test_open_browser_skips_goto_during_user_action(monkeypatch, tmp_path):
    from suno_browser_agent.application.job_service import JobService
    from suno_browser_agent.core.types import JobState, JobType
    from suno_browser_agent.persistence.database import connect
    from suno_browser_agent.persistence.repositories import JobRepository

    repo = JobRepository(connect(tmp_path / "uar.sqlite3"))
    svc = JobService(repo, app_version="0.1.0", catalog_version="2026.07.1")
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    svc.transition(job, JobState.STARTING_BROWSER)
    svc.transition(job, JobState.CHECKING_LOGIN)
    svc.transition(job, JobState.USER_ACTION_REQUIRED, reason="captcha")

    calls = await _open_with(monkeypatch, SlowRuntime(), repo)
    assert calls["goto"] == 0
