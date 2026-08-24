"""화면 기반 Capability 탐지 (스펙 §7, 2차 요구사항 §11).

고정 Enum을 신뢰하지 않는다 — 현재 화면에서 선택 가능한 것만 보고한다.
"""

from playwright.async_api import Page

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.base_page import exists, find
from suno_browser_agent.core.exceptions import LocatorNotFoundError


async def detect(page: Page, catalog: LocatorCatalog) -> dict:
    modes = []
    if await exists(page, catalog, "create", "prompt_input"):
        modes.append("simple")
    if await exists(page, catalog, "create", "custom_mode_toggle"):
        modes.append("custom")
    options = {
        "instrumental": await exists(page, catalog, "create", "instrumental_toggle"),
    }
    try:
        selector = await find(page, catalog, "create", "model_selector")
        texts = await selector.locator("option").all_text_contents()
        models = [t.strip() for t in texts if t.strip()]
    except LocatorNotFoundError:
        models = []
    return {
        "models": models,
        "modes": modes,
        "options": options,
        "catalog_version": catalog.version,
    }
