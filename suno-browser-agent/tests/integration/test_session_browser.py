import pytest

from suno_browser_agent.application.session_service import BrowserSessionService
from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.runtime import BrowserRuntime
from suno_browser_agent.core.config import Settings
from tests.contract.conftest import fixture_uri


@pytest.mark.browser
async def test_open_browser_probes_create_fixture(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    runtime = BrowserRuntime(settings)
    service = BrowserSessionService(
        runtime,
        LocatorCatalog.default(),
        create_url=fixture_uri("create_logged_in.html"),
    )
    try:
        status = await service.open_browser()
        assert status.browser_running is True
        assert status.logged_in == "yes"
        assert status.requires_user_action is False
    finally:
        await runtime.stop()
