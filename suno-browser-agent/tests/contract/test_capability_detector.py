import pytest

from suno_browser_agent.browser.capability_detector import detect
from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


async def test_detect_on_full_create_form(browser_page):
    catalog = LocatorCatalog.default()
    await browser_page.goto(fixture_uri("create_form.html"))
    caps = await detect(browser_page, catalog)
    assert caps == {
        "models": ["v4.5", "v5"],
        "modes": ["simple", "custom"],
        "options": {"instrumental": True},
        "catalog_version": "2026.07.1",
    }


async def test_detect_degrades_when_elements_missing(browser_page):
    catalog = LocatorCatalog.default()
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    caps = await detect(browser_page, catalog)
    assert caps["models"] == []
    assert caps["modes"] == ["simple"]
    assert caps["options"] == {"instrumental": False}


async def test_detect_reports_no_modes_when_logged_out(browser_page):
    catalog = LocatorCatalog.default()
    await browser_page.goto(fixture_uri("logged_out.html"))
    caps = await detect(browser_page, catalog)
    assert caps["modes"] == []
