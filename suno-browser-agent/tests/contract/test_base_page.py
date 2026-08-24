import pytest

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.base_page import exists, find
from suno_browser_agent.core.exceptions import LocatorAmbiguousError, LocatorNotFoundError
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def test_find_matches_primary_role_candidate(browser_page, catalog):
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    locator = await find(browser_page, catalog, "create", "prompt_input")
    await locator.fill("hello")
    assert await locator.input_value() == "hello"


async def test_find_falls_back_to_placeholder(browser_page, catalog):
    await browser_page.goto(fixture_uri("label_variant.html"))
    locator = await find(browser_page, catalog, "create", "prompt_input")
    assert await locator.count() == 1


async def test_ambiguous_match_raises(browser_page, catalog):
    await browser_page.goto(fixture_uri("ambiguous.html"))
    with pytest.raises(LocatorAmbiguousError):
        await find(browser_page, catalog, "create", "create_button")


async def test_missing_element_raises_and_exists_false(browser_page, catalog):
    await browser_page.goto(fixture_uri("logged_out.html"))
    with pytest.raises(LocatorNotFoundError):
        await find(browser_page, catalog, "create", "prompt_input")
    assert await exists(browser_page, catalog, "create", "prompt_input") is False
    assert await exists(browser_page, catalog, "login", "login_marker") is True
