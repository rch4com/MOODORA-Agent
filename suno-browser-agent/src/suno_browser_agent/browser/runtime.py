"""Playwright Persistent Context 런타임 (스펙 §4.1).

브라우저 소유는 이 클래스 단일 지점이다. 제품 런타임은 항상 표시형(Headed)이며
(Settings 가드), Page Object·Workflow는 이 런타임을 통해서만 페이지를 얻는다.
"""

import asyncio

from playwright.async_api import BrowserContext, Page, Playwright, async_playwright

from suno_browser_agent.browser.profile_manager import ProfileLock
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import BrowserLaunchError


class BrowserRuntime:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._lock = ProfileLock(settings.profile_dir)
        self._pw: Playwright | None = None
        self._context: BrowserContext | None = None
        self._op_lock = asyncio.Lock()
        self._interaction_lock = asyncio.Lock()

    @property
    def running(self) -> bool:
        return self._context is not None

    @property
    def interaction_lock(self) -> asyncio.Lock:
        """화면 판독·조작 구간의 단일 직렬화 지점.

        세션 서비스와 JobWorker가 공유한다. 획득 순서는 항상
        interaction_lock -> _op_lock 단방향(역순 금지 — 데드락 방지).
        """
        return self._interaction_lock

    def profile_locked_by_other(self) -> bool:
        return self._lock.locked_by_other()

    async def start(self) -> BrowserContext:
        async with self._op_lock:
            return await self._start_locked()

    async def _start_locked(self) -> BrowserContext:
        if self._context is not None:
            return self._context
        self._lock.acquire()
        try:
            self._settings.profile_dir.mkdir(parents=True, exist_ok=True)
            self._pw = await async_playwright().start()
            channel = (
                None
                if self._settings.browser_channel == "chromium"
                else self._settings.browser_channel
            )
            self._context = await self._pw.chromium.launch_persistent_context(
                str(self._settings.profile_dir),
                headless=self._settings.browser_headless,
                channel=channel,
            )
        except Exception as e:
            await self._cleanup_partial()
            self._lock.release()
            raise BrowserLaunchError(str(e)) from e
        return self._context

    async def page(self) -> Page:
        """가장 최근에 열린(닫히지 않은) 페이지를 반환한다.

        OAuth 로그인 팝업 등 새 페이지가 뜨는 경우 최신 페이지가 사용자
        상호작용의 실제 대상이다. 팝업이 닫히면 다시 원래 페이지로 돌아간다.
        """
        context = await self.start()
        open_pages = [p for p in context.pages if not p.is_closed()]
        if open_pages:
            return open_pages[-1]
        return await context.new_page()

    async def stop(self) -> None:
        async with self._op_lock:
            await self._stop_locked()

    async def _stop_locked(self) -> None:
        context, self._context = self._context, None
        pw, self._pw = self._pw, None
        try:
            if context is not None:
                await context.close()
        finally:
            try:
                if pw is not None:
                    await pw.stop()
            finally:
                self._lock.release()

    async def _cleanup_partial(self) -> None:
        pw, self._pw = self._pw, None
        self._context = None
        if pw is not None:
            try:
                await pw.stop()
            except Exception:  # noqa: BLE001 - launch 실패 원인 예외 보존을 우선한다
                pass
