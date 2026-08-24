"""실패 진단 자료 수집 (2차 요구사항 §21.3).

Page에서 마스킹된 URL·스크린샷·제한된 접근성 Snapshot만 뽑는다. 진단 수집이
원인 예외를 가려서는 안 되므로 개별 실패는 notes에 남기고 예외를 올리지 않는다.
Playwright Trace는 '고급 진단 설정 시' 항목이라 MVP 범위에 없다.
DB·상태 전환은 모른다 (Page Object 계층 규칙).
"""

import logging
from pathlib import Path

from playwright.async_api import Page

from suno_browser_agent.core.security import mask_text, mask_url

logger = logging.getLogger(__name__)

SCREENSHOT_NAME = "screenshot.png"
ARIA_SNAPSHOT_LIMIT = 4000


async def capture_page(page: Page, dest_dir: Path, *, screenshot: bool = True) -> dict:
    """dest_dir에 스크린샷을 쓰고 마스킹된 페이지 컨텍스트를 반환한다."""
    details: dict = {}
    notes: list[str] = []

    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        notes.append(f"dest_dir: {type(e).__name__}")

    try:
        details["url"] = mask_url(page.url)
    except Exception as e:  # noqa: BLE001 - 죽은 페이지도 진단 대상이다
        notes.append(f"url: {type(e).__name__}")

    if screenshot:
        try:
            await page.screenshot(path=str(dest_dir / SCREENSHOT_NAME))
            details["screenshot"] = SCREENSHOT_NAME
        except Exception as e:  # noqa: BLE001
            notes.append(f"screenshot: {type(e).__name__}")
    else:
        notes.append("screenshot: disabled")

    try:
        snapshot = await page.locator("body").aria_snapshot()
        details["aria_snapshot"] = mask_text(snapshot)[:ARIA_SNAPSHOT_LIMIT]
    except Exception as e:  # noqa: BLE001
        notes.append(f"aria_snapshot: {type(e).__name__}")

    if notes:
        details["notes"] = notes
        logger.info(
            "diagnostics partial url=%s notes=%s", details.get("url"), notes
        )
    return details
