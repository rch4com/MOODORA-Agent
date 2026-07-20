"""세션 상태 MCP 도구. Tool 계층은 브라우저를 직접 조작하지 않는다."""

from dataclasses import asdict

from application.session_service import SessionService
from core.result import ok


async def get_session_status(sessions: SessionService) -> dict:
    status = await sessions.status()
    return ok("suno_get_session_status", asdict(status))


def register(mcp, sessions: SessionService) -> None:
    @mcp.tool()
    async def suno_get_session_status() -> dict:
        """브라우저 실행·로그인·프로필 잠금 상태를 반환한다."""
        return await get_session_status(sessions)
