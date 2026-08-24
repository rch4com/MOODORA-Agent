import pytest

from suno_browser_agent.browser.runtime import BrowserRuntime
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import BrowserProfileLockedError


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


@pytest.mark.browser
async def test_persistent_context_starts_and_reuses_profile(tmp_path):
    settings = _settings(tmp_path)
    runtime = BrowserRuntime(settings)
    await runtime.start()
    assert runtime.running is True
    page = await runtime.page()
    await page.goto("about:blank")
    await runtime.stop()
    assert runtime.running is False
    assert settings.profile_dir.exists()

    second = BrowserRuntime(settings)
    await second.start()
    await second.stop()


@pytest.mark.browser
async def test_second_runtime_blocked_while_running(tmp_path):
    settings = _settings(tmp_path)
    first = BrowserRuntime(settings)
    await first.start()
    second = BrowserRuntime(settings)
    with pytest.raises(BrowserProfileLockedError):
        await second.start()
    assert second.profile_locked_by_other() is True  # 미보유 인스턴스 관점에선 잠김
    await first.stop()
