"""결과 카드 피드 판독 (스펙 §5 결과 탐지). 판독·다운로드 링크만 담당한다.

미리듣기 존재만으로 완료 처리하지 않는다 — Download 요소가 완료의 증거다.
"""

from playwright.async_api import Locator, Page

from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.pages.base_page import resolve


class FeedPage:
    def __init__(self, page: Page, catalog: LocatorCatalog):
        self._page = page
        self._catalog = catalog

    def _cards(self) -> Locator:
        spec = self._catalog.candidates("feed", "song_cards")[0]
        return resolve(self._page, spec)

    async def card_ids(self) -> list[str]:
        cards = self._cards()
        ids: list[str] = []
        for index in range(await cards.count()):
            card_id = await cards.nth(index).get_attribute("data-song-id")
            if card_id:
                ids.append(card_id)
        return ids

    def _card(self, card_id: str) -> Locator:
        escaped = card_id.replace("\\", "\\\\").replace('"', '\\"')
        return self._page.locator(f'article[data-song-id="{escaped}"]')

    async def is_complete(self, card_id: str) -> bool:
        link = self._card(card_id).get_by_role("link", name="Download", exact=True)
        return await link.count() > 0

    def download_link(self, card_id: str) -> Locator:
        return self._card(card_id).get_by_role("link", name="Download", exact=True)
