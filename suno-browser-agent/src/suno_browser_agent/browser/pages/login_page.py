"""로그인·사용자 개입 상태 판별 (스펙 §5, §7).

판별만 수행한다. CAPTCHA iframe을 클릭하거나 우회하는 코드는 금지다(스펙 §3.2).
상태 전환·알림은 application 계층(JobService·SessionService)의 책임이다.
"""

from dataclasses import dataclass

from playwright.async_api import Page

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.base_page import exists

CAPTCHA_TEXT_HINTS = ("verify you are human", "captcha", "challenge")


@dataclass(frozen=True)
class SessionProbe:
    logged_in: str  # "yes" | "no" | "unknown"
    user_action_reason: str | None  # None | "login" | "captcha" | "terms" | "unknown_dialog"


async def probe(page: Page, catalog: LocatorCatalog) -> SessionProbe:
    if await _captcha_visible(page):
        return SessionProbe(logged_in="unknown", user_action_reason="captcha")
    if await exists(page, catalog, "login", "login_marker"):
        return SessionProbe(logged_in="no", user_action_reason="login")
    if await exists(page, catalog, "create", "prompt_input"):
        return SessionProbe(logged_in="yes", user_action_reason=None)
    return SessionProbe(logged_in="unknown", user_action_reason="unknown_dialog")


async def _captcha_visible(page: Page) -> bool:
    for hint in CAPTCHA_TEXT_HINTS:
        if await page.get_by_text(hint).count() > 0:
            return True
        if await page.locator(f'iframe[title*="{hint}" i]').count() > 0:
            return True
    return False
