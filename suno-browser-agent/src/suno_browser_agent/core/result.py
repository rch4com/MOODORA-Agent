"""MCP 공통 응답 Envelope (스펙 §6, 2차 요구사항 §17.2)."""

from typing import Any

from pydantic import BaseModel

from suno_browser_agent.core.exceptions import SunoBrowserError
from suno_browser_agent.core.security import mask_text


class ErrorInfo(BaseModel):
    code: str
    message: str


class UserAction(BaseModel):
    type: str  # "captcha" | "login" | "terms" | "approval" | "unknown_dialog"
    resume_tool: str


class Envelope(BaseModel):
    success: bool
    tool: str
    data: dict[str, Any] = {}
    error: ErrorInfo | None = None
    requires_user_action: bool = False
    user_action: UserAction | None = None


def ok(tool: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return Envelope(success=True, tool=tool, data=data or {}).model_dump()


def fail(
    tool: str,
    exc: SunoBrowserError,
    data: dict[str, Any] | None = None,
    user_action: UserAction | None = None,
) -> dict[str, Any]:
    return Envelope(
        success=False,
        tool=tool,
        data=data or {},
        error=ErrorInfo(code=exc.code, message=mask_text(str(exc))),
        requires_user_action=exc.user_actionable or user_action is not None,
        user_action=user_action,
    ).model_dump()
