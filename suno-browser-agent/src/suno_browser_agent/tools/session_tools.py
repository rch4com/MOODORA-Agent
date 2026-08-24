"""세션 MCP 도구. Tool 계층은 브라우저를 직접 조작하지 않는다."""

from dataclasses import asdict

from suno_browser_agent.application.session_service import SessionService
from suno_browser_agent.core.exceptions import SunoBrowserError
from suno_browser_agent.core.result import fail, ok


async def get_session_status(sessions: SessionService) -> dict:
    try:
        status = await sessions.status()
    except SunoBrowserError as exc:
        return fail("suno_get_session_status", exc)
    return ok("suno_get_session_status", asdict(status))


async def open_browser(sessions: SessionService) -> dict:
    try:
        status = await sessions.open_browser()
    except SunoBrowserError as exc:
        return fail("suno_open_browser", exc)
    return ok("suno_open_browser", asdict(status))


def register(mcp, sessions: SessionService) -> None:
    @mcp.tool()
    async def suno_get_session_status() -> dict:
        """브라우저 실행·로그인·프로필 잠금 상태를 반환한다."""
        return await get_session_status(sessions)

    @mcp.tool()
    async def suno_open_browser() -> dict:
        """로그인·수동 조작을 위해 Suno 브라우저를 표시한다."""
        return await open_browser(sessions)
