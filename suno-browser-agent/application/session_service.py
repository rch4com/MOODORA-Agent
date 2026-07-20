"""브라우저 세션 상태 조회. Plan 2에서 Playwright 기반 구현으로 교체된다."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SessionStatus:
    browser_running: bool
    logged_in: str  # "yes" | "no" | "unknown"
    requires_user_action: bool
    profile_locked: bool


class SessionService(Protocol):
    async def status(self) -> SessionStatus: ...


class NullSessionService:
    """브라우저 계층이 없는 동안 사용하는 기본 구현."""

    async def status(self) -> SessionStatus:
        return SessionStatus(
            browser_running=False,
            logged_in="unknown",
            requires_user_action=False,
            profile_locked=False,
        )
