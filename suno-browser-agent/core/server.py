"""FastMCP 서버 조립. stdout은 MCP 프로토콜 전용이다."""

from mcp.server.fastmcp import FastMCP

from application.session_service import NullSessionService, SessionService
from core.config import Settings
from tools import session_tools


def build_server(
    settings: Settings, sessions: SessionService | None = None
) -> FastMCP:
    mcp = FastMCP("suno-browser-agent")
    session_tools.register(mcp, sessions or NullSessionService())
    return mcp
