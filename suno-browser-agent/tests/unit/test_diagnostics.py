"""실패 진단 아티팩트 수집 (2차 요구사항 §21.3).

수집은 원인 예외를 가려서는 안 되므로 개별 실패를 notes로만 남긴다.
"""

from pathlib import Path

from suno_browser_agent.browser.diagnostics import ARIA_SNAPSHOT_LIMIT, SCREENSHOT_NAME, capture_page


class _FakeLocator:
    def __init__(self, snapshot):
        self._snapshot = snapshot

    async def aria_snapshot(self) -> str:
        if isinstance(self._snapshot, Exception):
            raise self._snapshot
        return self._snapshot


class _FakePage:
    def __init__(
        self,
        url: str = "https://suno.com/create?session_token=s3cret",
        snapshot="- button \"Create\"",
        screenshot_error: Exception | None = None,
    ):
        self.url = url
        self._snapshot = snapshot
        self._screenshot_error = screenshot_error

    def locator(self, selector: str) -> _FakeLocator:
        assert selector == "body"
        return _FakeLocator(self._snapshot)

    async def screenshot(self, path: str, **kwargs) -> None:
        if self._screenshot_error is not None:
            raise self._screenshot_error
        Path(path).write_bytes(b"\x89PNG fake")


async def test_capture_masks_url_query(tmp_path):
    details = await capture_page(_FakePage(), tmp_path)
    assert "s3cret" not in details["url"]
    assert details["url"] == "https://suno.com/create?***"


async def test_capture_writes_screenshot(tmp_path):
    details = await capture_page(_FakePage(), tmp_path)
    assert details["screenshot"] == SCREENSHOT_NAME
    assert (tmp_path / SCREENSHOT_NAME).stat().st_size > 0


async def test_capture_skips_screenshot_when_disabled(tmp_path):
    details = await capture_page(_FakePage(), tmp_path, screenshot=False)
    assert "screenshot" not in details
    assert not (tmp_path / SCREENSHOT_NAME).exists()
    assert any("screenshot" in note for note in details["notes"])


async def test_capture_survives_screenshot_failure(tmp_path):
    page = _FakePage(screenshot_error=RuntimeError("page crashed"))
    details = await capture_page(page, tmp_path)
    assert "screenshot" not in details
    assert any("screenshot" in note for note in details["notes"])
    assert details["url"].startswith("https://suno.com/create")


async def test_capture_masks_and_truncates_aria_snapshot(tmp_path):
    noisy = "- text: user@example.com\n" + "- button \"x\"\n" * 5000
    details = await capture_page(_FakePage(snapshot=noisy), tmp_path)
    assert "user@example.com" not in details["aria_snapshot"]
    assert len(details["aria_snapshot"]) <= ARIA_SNAPSHOT_LIMIT


async def test_capture_survives_aria_snapshot_failure(tmp_path):
    page = _FakePage(snapshot=RuntimeError("detached"))
    details = await capture_page(page, tmp_path)
    assert "aria_snapshot" not in details
    assert any("aria_snapshot" in note for note in details["notes"])


async def test_capture_survives_dead_page(tmp_path):
    details = await capture_page(object(), tmp_path)
    assert details["notes"]
    assert "url" not in details
