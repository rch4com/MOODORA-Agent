import pytest

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.create_page import CreatePage
from suno_browser_agent.core.exceptions import InputValidationError
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def _open(browser_page, catalog) -> CreatePage:
    await browser_page.goto(fixture_uri("create_form.html"))
    return CreatePage(browser_page, catalog)


async def test_fill_prompt_preserves_unicode_and_newlines(browser_page, catalog):
    page = await _open(browser_page, catalog)
    prompt = "비 오는 서울의 새벽 드라이브\n따뜻한 시티팝"
    await page.fill_prompt(prompt)  # 재독 검증 포함 — 예외 없으면 성공


async def test_truncated_title_raises(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.enable_custom_mode()
    with pytest.raises(InputValidationError):
        await page.fill_custom_fields("가" * 100, "lyrics", "style")  # maxlength 80


async def test_custom_fields_roundtrip(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.enable_custom_mode()
    await page.fill_custom_fields("여름 저녁", "첫 줄\n둘째 줄", "warm acoustic folk")


async def test_set_toggle_is_idempotent(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.set_instrumental(True)
    await page.set_instrumental(True)  # 이미 켜져 있으면 클릭하지 않음
    toggle = browser_page.get_by_role("switch", name="Instrumental")
    assert await toggle.get_attribute("aria-checked") == "true"
    await page.set_instrumental(False)
    assert await toggle.get_attribute("aria-checked") == "false"


async def test_click_create_once_clicks_exactly_once(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.click_create_once()
    button = browser_page.get_by_role("button", name="Create")
    assert await button.get_attribute("data-clicks") == "1"


async def test_is_current(browser_page, catalog):
    page = await _open(browser_page, catalog)
    assert await page.is_current() is True
    await browser_page.goto(fixture_uri("logged_out.html"))
    assert await CreatePage(browser_page, catalog).is_current() is False
