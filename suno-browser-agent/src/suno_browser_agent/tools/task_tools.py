"""Job 조회·취소 MCP 도구 (스펙 §6). 상태 변경은 JobService 경유만."""

import json

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.core.exceptions import (
    InputValidationError,
    JobNotFoundError,
    SunoBrowserError,
)
from suno_browser_agent.core.result import fail, ok
from suno_browser_agent.core.types import JobState
from suno_browser_agent.persistence.models import Job

_TITLE_LIMIT = 40


def job_summary(job: Job) -> dict:
    request = json.loads(job.request_json)
    title = (request.get("title") or request.get("prompt") or "")[:_TITLE_LIMIT]
    return {
        "id": job.id,
        "type": job.type.value,
        "state": job.state.value,
        "title": title,
        "current_step": job.current_step,
        "requires_user_action": job.requires_user_action,
        "user_action_reason": job.user_action_reason,
        "resume_state": job.resume_state,
        "approval_required": job.approval_required,
        "approved_at": job.approved_at,
        "submit_attempted_at": job.submit_attempted_at,
        "submit_confirmed": job.submit_confirmed,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "diagnostic_id": job.diagnostic_id,
        "retry_count": job.retry_count,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "result": json.loads(job.result_json) if job.result_json else None,
    }


def _load(job_service: JobService, job_id: str) -> Job:
    job = job_service.repo.get(job_id)
    if job is None:
        raise JobNotFoundError(f"작업을 찾을 수 없음: {job_id}")
    return job


async def get_task(job_service: JobService, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
    except SunoBrowserError as exc:
        return fail("suno_get_task", exc)
    return ok("suno_get_task", job_summary(job))


async def list_tasks(
    job_service: JobService, state: str | None = None, limit: int = 20
) -> dict:
    try:
        state_filter = JobState(state) if state else None
    except ValueError:
        return fail(
            "suno_list_tasks",
            InputValidationError(f"알 수 없는 상태 필터: {state}"),
        )
    jobs = job_service.repo.list_jobs(state=state_filter, limit=limit)
    return ok("suno_list_tasks", {"jobs": [job_summary(j) for j in jobs]})


async def cancel_task(job_service: JobService, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
        job_service.transition(job, JobState.CANCELLED)
    except SunoBrowserError as exc:
        return fail("suno_cancel_task", exc)
    submitted = job.submit_attempted_at is not None
    data = job_summary(job)
    data["submitted"] = submitted
    if submitted:
        data["note"] = "이미 제출된 작업 — Suno 생성 자체는 취소되지 않으며 로컬 추적만 중단됨"
    return ok("suno_cancel_task", data)


def register(mcp, job_service: JobService) -> None:
    @mcp.tool()
    async def suno_get_task(job_id: str) -> dict:
        """로컬 Job의 상태·단계·오류를 조회한다."""
        return await get_task(job_service, job_id)

    @mcp.tool()
    async def suno_list_tasks(state: str | None = None, limit: int = 20) -> dict:
        """Job 목록을 조회한다 (state 필터 선택)."""
        return await list_tasks(job_service, state, limit)

    @mcp.tool()
    async def suno_cancel_task(job_id: str) -> dict:
        """미제출 Job을 취소한다. 제출된 Job은 로컬 추적만 중단된다."""
        return await cancel_task(job_service, job_id)
