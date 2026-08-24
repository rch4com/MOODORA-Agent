import pytest

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.login_page import SessionProbe, probe
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def test_logged_in_create_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    assert await probe(browser_page, catalog) == SessionProbe("yes", None)


async def test_logged_out_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("logged_out.html"))
    assert await probe(browser_page, catalog) == SessionProbe("no", "login")


async def test_captcha_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("captcha.html"))
    assert await probe(browser_page, catalog) == SessionProbe("unknown", "captcha")


async def test_unknown_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("unknown_dialog.html"))
    assert await probe(browser_page, catalog) == SessionProbe(
        "unknown", "unknown_dialog"
    )


async def test_captcha_iframe_only_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("captcha_iframe_only.html"))
    assert await probe(browser_page, catalog) == SessionProbe("unknown", "captcha")


async def test_logged_out_with_duplicate_signin_buttons(browser_page, catalog):
    await browser_page.goto(fixture_uri("logged_out_two_signin.html"))
    assert await probe(browser_page, catalog) == SessionProbe("no", "login")
