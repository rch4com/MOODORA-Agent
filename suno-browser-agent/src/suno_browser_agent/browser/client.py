"""SunoBrowserClient Protocol (스펙 §4.2).

Browser Workflow Facade의 공개 계약. 구현체는 Plan 5의 Workflow 조립에서
제공되며, 도구 계층은 이 Protocol만 알면 된다. 반환 dict의 구체 스키마는
Plan 5에서 DTO로 승격한다.
"""

from typing import Protocol, runtime_checkable

from suno_browser_agent.core.types import SessionStatus


@runtime_checkable
class SunoBrowserClient(Protocol):
    async def ensure_session(self) -> SessionStatus: ...

    async def generate_music(self, request: dict) -> dict: ...

    async def generate_custom_music(self, request: dict) -> dict: ...

    async def get_job(self, job_id: str) -> dict: ...

    async def resume_job(self, job_id: str) -> dict: ...

    async def cancel_job(self, job_id: str) -> dict: ...
