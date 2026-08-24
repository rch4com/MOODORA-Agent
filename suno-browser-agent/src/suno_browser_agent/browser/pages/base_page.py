"""LocatorSpec -> Playwright Locator 해석과 fallback 탐색 (스펙 §7).

Page Object 계층의 공통 기반. 화면 판별·조회만 담당하며 DB·상태 전환을 모른다.
Locator 실패 로그에는 이름·by·매치 수·마스킹된 URL만 기록한다.
"""

import logging

from playwright.async_api import Error as PlaywrightError, Locator, Page

from suno_browser_agent.browser.locator_catalog import LocatorCatalog, LocatorSpec
from suno_browser_agent.core.exceptions import (
    ConfigurationError,
    LocatorAmbiguousError,
    LocatorNotFoundError,
    NavigationError,
)
from suno_browser_agent.core.security import mask_text, mask_url

logger = logging.getLogger(__name__)


def resolve(page: Page, spec: LocatorSpec) -> Locator:
    if spec.by == "role":
        name = spec.params.get("name")
        if name is not None:
            return page.get_by_role(spec.params["role"], name=name)
        return page.get_by_role(spec.params["role"])
    if spec.by == "label":
        return page.get_by_label(spec.params["value"])
    if spec.by == "placeholder":
        return page.get_by_placeholder(spec.params["value"])
    if spec.by == "text":
        return page.get_by_text(spec.params["value"])
    if spec.by == "test_id":
        return page.get_by_test_id(spec.params["value"])
    if spec.by == "css":
        return page.locator(spec.params["value"])
    raise ConfigurationError(f"해석할 수 없는 locator 방식: {spec.by}")


async def find(
    page: Page, catalog: LocatorCatalog, page_name: str, element: str
) -> Locator:
    for spec in catalog.candidates(page_name, element):
        locator = resolve(page, spec)
        count = await locator.count()
        if count == 1:
            return locator
        logger.info(
            "locator_miss name=%s.%s by=%s count=%d url=%s",
            page_name,
            element,
            spec.by,
            count,
            mask_url(page.url),
        )
        if count > 1:
            raise LocatorAmbiguousError(f"{page_name}.{element}: {count} matches")
    raise LocatorNotFoundError(f"{page_name}.{element}")


async def exists(
    page: Page, catalog: LocatorCatalog, page_name: str, element: str
) -> bool:
    """존재 판별. 다중 매치는 '존재함'이다 — Ambiguous 규칙(스펙 §7)은
    클릭 대상 선택(find)의 안전장치이며 존재 판별에는 적용하지 않는다."""
    try:
        await find(page, catalog, page_name, element)
    except LocatorNotFoundError:
        return False
    except LocatorAmbiguousError:
        return True
    return True


async def goto(page: Page, url: str) -> None:
    """page.goto의 Playwright 원시 예외를 NavigationError로 래핑한다.

    원인 예외 메시지에도 원본 URL이 들어갈 수 있으므로, 마스킹된 메시지의
    새 예외를 __cause__로 연결해 diagnostics 저장 시에도 누출되지 않게 한다.
    """
    masked = mask_url(url)
    try:
        await page.goto(url)
    except PlaywrightError as e:
        raise NavigationError(f"페이지 이동 실패: {masked}") from NavigationError(
            f"원인: {mask_text(str(e))}"
        )
