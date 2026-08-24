import pytest

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.feed_page import FeedPage
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def test_card_ids_lists_all_cards(browser_page, catalog):
    await browser_page.goto(fixture_uri("feed_generating.html"))
    feed = FeedPage(browser_page, catalog)
    assert await feed.card_ids() == ["old-1", "new-1", "new-2"]


async def test_is_complete_requires_download_link(browser_page, catalog):
    await browser_page.goto(fixture_uri("feed_generating.html"))
    feed = FeedPage(browser_page, catalog)
    assert await feed.is_complete("old-1") is True
    assert await feed.is_complete("new-1") is False


async def test_complete_fixture_all_downloadable(browser_page, catalog):
    await browser_page.goto(fixture_uri("feed_complete.html"))
    feed = FeedPage(browser_page, catalog)
    assert await feed.is_complete("new-1") is True
    assert await feed.is_complete("new-2") is True


async def test_card_id_with_quote_does_not_break_selector(browser_page, catalog):
    html = (
        '<!DOCTYPE html><html><body><section>'
        '<article data-song-id=\'a"b\'><a download="x" '
        'href="data:audio/mpeg;base64,SUQzBAA=">Download</a></article>'
        '</section></body></html>'
    )
    await browser_page.set_content(html)
    feed = FeedPage(browser_page, catalog)
    assert 'a"b' in await feed.card_ids()
    assert await feed.is_complete('a"b') is True
