"""Capability 조회 MCP 도구. Tool 계층은 브라우저를 직접 조작하지 않는다."""

from suno_browser_agent.application.session_service import SessionService
from suno_browser_agent.core.exceptions import SunoBrowserError
from suno_browser_agent.core.result import fail, ok


async def list_capabilities(sessions: SessionService) -> dict:
    try:
        data = await sessions.detect_capabilities()
    except SunoBrowserError as exc:
        return fail("suno_list_capabilities", exc)
    return ok("suno_list_capabilities", data)


def register(mcp, sessions: SessionService) -> None:
    @mcp.tool()
    async def suno_list_capabilities() -> dict:
        """현재 Create 화면에서 탐지한 모델·모드·옵션을 반환한다."""
        return await list_capabilities(sessions)
