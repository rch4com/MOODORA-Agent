from suno_browser_agent.application.session_service import NullSessionService
from suno_browser_agent.tools.info_tools import list_capabilities


async def test_null_capabilities_envelope():
    body = await list_capabilities(NullSessionService())
    assert body["success"] is True
    assert body["tool"] == "suno_list_capabilities"
    assert body["data"] == {
        "models": [], "modes": [], "options": {}, "catalog_version": None,
    }


async def test_tool_wraps_errors():
    from suno_browser_agent.core.exceptions import BrowserLaunchError

    class Exploding:
        async def detect_capabilities(self):
            raise BrowserLaunchError("no chromium")

    body = await list_capabilities(Exploding())
    assert body["success"] is False
    assert body["error"]["code"] == "BROWSER_LAUNCH"
