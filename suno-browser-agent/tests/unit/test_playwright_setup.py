import os

import pytest


def test_playwright_importable():
    from playwright.async_api import async_playwright

    assert async_playwright is not None


async def test_chromium_launches_headless():
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        await browser.close()


@pytest.mark.browser
def test_browser_marker_is_gated():
    assert os.environ.get("RUN_BROWSER_IT") == "1"
