"""FastMCP 서버 조립. stdout은 MCP 프로토콜 전용이다."""

from mcp.server.fastmcp import FastMCP

from application.session_service import BrowserSessionService, SessionService
from browser.locator_catalog import LocatorCatalog
from browser.runtime import BrowserRuntime
from core.config import Settings
from persistence.database import connect
from persistence.repositories import JobRepository
from tools import info_tools, session_tools


def build_server(
    settings: Settings, sessions: SessionService | None = None
) -> FastMCP:
    if sessions is None:
        runtime = BrowserRuntime(settings)
        repo = JobRepository(connect(settings.db_path))
        sessions = BrowserSessionService(
            runtime, LocatorCatalog.default(), repo=repo
        )
    mcp = FastMCP("suno-browser-agent")
    session_tools.register(mcp, sessions)
    info_tools.register(mcp, sessions)
    return mcp
