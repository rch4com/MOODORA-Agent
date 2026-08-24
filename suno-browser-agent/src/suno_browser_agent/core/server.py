"""FastMCP 서버 조립. stdout은 MCP 프로토콜 전용이다."""

from mcp.server.fastmcp import FastMCP

from suno_browser_agent.application.session_service import SessionService
from suno_browser_agent.core.config import Settings
from suno_browser_agent.tools import audio_tools, info_tools, session_tools, task_tools


def build_server(
    settings: Settings, sessions: SessionService | None = None
) -> FastMCP:
    mcp = FastMCP("suno-browser-agent")
    if sessions is not None:
        session_tools.register(mcp, sessions)
        info_tools.register(mcp, sessions)
        return mcp

    from suno_browser_agent.application.app_context import AppContext
    from suno_browser_agent.application.worker import JobWorker

    ctx = AppContext.build(settings)
    ctx.recovery.recover()
    worker = JobWorker(ctx, notifier=ctx.notifier)
    session_tools.register(mcp, ctx.sessions)
    info_tools.register(mcp, ctx.sessions)
    task_tools.register(mcp, ctx.job_service)
    audio_tools.register(mcp, ctx.job_service, ctx.settings, worker)
    return mcp
