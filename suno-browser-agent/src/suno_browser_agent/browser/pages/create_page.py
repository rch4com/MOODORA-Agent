"""Create 화면 Page Object (스펙 §5, 2차 요구사항 §14.3).

화면 조작·입력 검증만 담당한다. 클릭 중복 방지 정책은 JobService의
ensure_can_submit이 결정하며, 이 클래스는 '1회 클릭 메서드'만 제공한다.
"""

from playwright.async_api import Page

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.base_page import exists, find
from suno_browser_agent.core.exceptions import InputValidationError


class CreatePage:
    def __init__(self, page: Page, catalog: LocatorCatalog):
        self._page = page
        self._catalog = catalog

    async def is_current(self) -> bool:
        return await exists(self._page, self._catalog, "create", "prompt_input")

    async def fill_prompt(self, prompt: str) -> None:
        await self._fill_verified("prompt_input", prompt)

    async def enable_custom_mode(self) -> None:
        await self._set_toggle("custom_mode_toggle", True)

    async def set_instrumental(self, enabled: bool) -> None:
        await self._set_toggle("instrumental_toggle", enabled)

    async def fill_custom_fields(self, title: str, lyrics: str, style: str) -> None:
        await self._fill_verified("title_input", title)
        await self._fill_verified("lyrics_input", lyrics)
        await self._fill_verified("style_input", style)

    async def click_create_once(self) -> None:
        button = await find(self._page, self._catalog, "create", "create_button")
        await button.click()

    async def _fill_verified(self, element: str, value: str) -> None:
        box = await find(self._page, self._catalog, "create", element)
        await box.fill(value)
        actual = await box.input_value()
        if actual != value:
            raise InputValidationError(
                f"{element} 입력 검증 실패: 요청 {len(value)}자, 실제 {len(actual)}자"
            )

    async def _set_toggle(self, element: str, enabled: bool) -> None:
        toggle = await find(self._page, self._catalog, "create", element)
        state = await toggle.get_attribute("aria-checked")
        if (state == "true") != enabled:
            await toggle.click()
            new_state = await toggle.get_attribute("aria-checked")
            if (new_state == "true") != enabled:
                raise InputValidationError(f"{element} 토글 전환 실패")
