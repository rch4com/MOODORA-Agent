from pathlib import Path

import pytest
from playwright.async_api import async_playwright

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def fixture_uri(name: str) -> str:
    return (FIXTURES / name).as_uri()


@pytest.fixture
async def browser_page():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page()
        page.set_default_timeout(3000)  # 3s — 깨진 다운로드 링크의 expect_download 대기 단축
        yield page
        await browser.close()
