"""실제 Chromium 페이지 대상 진단 수집 계약 (2차 요구사항 §21.3)."""

import pytest

from suno_browser_agent.browser.diagnostics import SCREENSHOT_NAME, capture_page
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


async def test_capture_writes_real_png_and_snapshot(browser_page, tmp_path):
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    details = await capture_page(browser_page, tmp_path)
    assert details["screenshot"] == SCREENSHOT_NAME
    assert (tmp_path / SCREENSHOT_NAME).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert details["aria_snapshot"].strip()
    assert details["url"].startswith("file:")
    assert "notes" not in details
