"""브라우저 세션 상태 조회 (스펙 §3.1, §5).

BrowserSessionService가 실제 구현이고, NullSessionService는 브라우저 없이
서버를 조립해야 하는 테스트·진단 경로용이다.
"""

import asyncio
from dataclasses import dataclass
from typing import Protocol

from browser.capability_detector import detect
from browser.locator_catalog import LocatorCatalog
from browser.pages.base_page import goto
from browser.pages.login_page import probe
from browser.runtime import BrowserRuntime
from core.config import SUNO_CREATE_URL
from core.types import JobState
from persistence.repositories import JobRepository


@dataclass(frozen=True)
class SessionStatus:
    browser_running: bool
    logged_in: str  # "yes" | "no" | "unknown"
    requires_user_action: bool
    profile_locked: bool


class SessionService(Protocol):
    async def status(self) -> SessionStatus: ...

    async def open_browser(self) -> SessionStatus: ...

    async def detect_capabilities(self) -> dict: ...


class NullSessionService:
    """브라우저 계층 없이 동작하는 기본 구현 (테스트·진단용)."""

    async def status(self) -> SessionStatus:
        return SessionStatus(
            browser_running=False,
            logged_in="unknown",
            requires_user_action=False,
            profile_locked=False,
        )

    async def open_browser(self) -> SessionStatus:
        return await self.status()

    async def detect_capabilities(self) -> dict:
        return {"models": [], "modes": [], "options": {}, "catalog_version": None}


class BrowserSessionService:
    """BrowserRuntime + SessionProbe 기반 실제 세션 서비스."""

    BUSY_STATES = (
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING, JobState.USER_ACTION_REQUIRED,  # 개입 대기 중에는 CAPTCHA·로그인 화면을 덮지 않는다
    )

    def __init__(
        self,
        runtime: BrowserRuntime,
        catalog: LocatorCatalog,
        create_url: str = SUNO_CREATE_URL,
        repo: JobRepository | None = None,
    ):
        self._runtime = runtime
        self._catalog = catalog
        self._create_url = create_url
        self._repo = repo
        self._svc_lock = asyncio.Lock()

    async def status(self) -> SessionStatus:
        async with self._svc_lock:
            return await self._status_unlocked()

    async def open_browser(self) -> SessionStatus:
        async with self._svc_lock:
            return await self._open_unlocked()

    async def detect_capabilities(self) -> dict:
        async with self._svc_lock:
            await self._open_unlocked()
            page = await self._runtime.page()
            return await detect(page, self._catalog)

    async def _status_unlocked(self) -> SessionStatus:
        if not self._runtime.running:
            return SessionStatus(
                browser_running=False,
                logged_in="unknown",
                requires_user_action=False,
                profile_locked=self._runtime.profile_locked_by_other(),
            )
        page = await self._runtime.page()
        result = await probe(page, self._catalog)
        return SessionStatus(
            browser_running=True,
            logged_in=result.logged_in,
            requires_user_action=result.user_action_reason is not None,
            profile_locked=False,
        )

    def _browser_busy(self) -> bool:
        if self._repo is None:
            return False
        return any(
            self._repo.list_jobs(state=state, limit=1)
            for state in self.BUSY_STATES
        )

    async def _open_unlocked(self) -> SessionStatus:
        await self._runtime.start()
        page = await self._runtime.page()
        if not self._browser_busy():
            await goto(page, self._create_url)
        return await self._status_unlocked()
