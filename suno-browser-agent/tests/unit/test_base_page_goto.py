import pytest
from playwright.async_api import Error as PlaywrightError

from suno_browser_agent.browser.pages.base_page import goto
from suno_browser_agent.core.exceptions import NavigationError


class _BoomPage:
    async def goto(self, url):
        raise PlaywrightError("net::ERR_NAME_NOT_RESOLVED")


class _OkPage:
    def __init__(self):
        self.visited = None

    async def goto(self, url):
        self.visited = url


async def test_goto_wraps_playwright_error_with_masked_url():
    with pytest.raises(NavigationError) as exc_info:
        await goto(_BoomPage(), "https://suno.com/create?code=SECRET")
    message = str(exc_info.value)
    assert "SECRET" not in message
    assert "?***" in message


async def test_goto_passes_through_on_success():
    page = _OkPage()
    await goto(page, "https://suno.com/create")
    assert page.visited == "https://suno.com/create"


async def test_goto_cause_does_not_leak_url():
    class _LeakyError(PlaywrightError):
        pass

    class _LeakyPage:
        async def goto(self, url):
            raise _LeakyError(f"failed loading {url}")

    with pytest.raises(NavigationError) as exc_info:
        await goto(_LeakyPage(), "https://suno.com/create?token=SECRET")
    chained = str(exc_info.value.__cause__) if exc_info.value.__cause__ else ""
    assert "SECRET" not in str(exc_info.value)
    assert "SECRET" not in chained
