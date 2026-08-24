"""생성·승인·재개 MCP 도구 (스펙 §6). Tool 계층은 브라우저를 직접 조작하지 않는다."""

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import (
    InvalidStateTransitionError,
    JobNotFoundError,
    SunoBrowserError,
)
from suno_browser_agent.core.result import fail, ok
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.models import utcnow
from suno_browser_agent.tools.task_tools import job_summary


def _load(job_service: JobService, job_id: str):
    job = job_service.repo.get(job_id)
    if job is None:
        raise JobNotFoundError(f"작업을 찾을 수 없음: {job_id}")
    return job


async def generate_music(
    job_service: JobService,
    settings: Settings,
    worker,
    prompt: str,
    instrumental: bool = False,
    require_approval: bool | None = None,
) -> dict:
    approval = (
        settings.require_approval_before_create
        if require_approval is None
        else require_approval
    )
    try:
        job = job_service.create_job(
            JobType.GENERATE,
            {"prompt": prompt, "instrumental": instrumental},
            approval_required=approval,
        )
    except SunoBrowserError as exc:
        return fail("suno_generate_music", exc)
    worker.ensure_started()
    worker.wake()
    return ok("suno_generate_music", job_summary(job))


async def generate_custom_music(
    job_service: JobService,
    settings: Settings,
    worker,
    title: str,
    lyrics: str,
    style: str,
    instrumental: bool = False,
    require_approval: bool | None = None,
) -> dict:
    approval = (
        settings.require_approval_before_create
        if require_approval is None
        else require_approval
    )
    try:
        job = job_service.create_job(
            JobType.CUSTOM_GENERATE,
            {
                "title": title,
                "lyrics": lyrics,
                "style": style,
                "instrumental": instrumental,
            },
            approval_required=approval,
        )
    except SunoBrowserError as exc:
        return fail("suno_generate_custom_music", exc)
    worker.ensure_started()
    worker.wake()
    return ok("suno_generate_custom_music", job_summary(job))


async def approve_task(job_service: JobService, worker, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
        if job.state != JobState.AWAITING_APPROVAL:
            raise InvalidStateTransitionError(
                f"{job_id}: 승인 대기 상태가 아님 ({job.state.value})"
            )
        job.approved_at = utcnow()
        job_service.repo.save_with_event(job, "approved", job.state, job.state)
    except SunoBrowserError as exc:
        return fail("suno_approve_task", exc)
    worker.ensure_started()
    worker.wake()
    return ok("suno_approve_task", job_summary(job))


async def resume_task(job_service: JobService, worker, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
        if job.state != JobState.USER_ACTION_REQUIRED or job.resume_state is None:
            raise InvalidStateTransitionError(
                f"{job_id}: 사용자 개입 대기 상태가 아님 ({job.state.value})"
            )
        if job.resume_state == JobState.SUBMITTING.value:
            raise InvalidStateTransitionError(
                f"{job_id}: 제출 여부가 불확실한 작업은 재개할 수 없음 — "
                f"브라우저에서 결과를 확인 후 suno_cancel_task로 로컬 추적을 "
                f"중단하거나 새 작업을 생성하세요"
            )
        job_service.transition(job, JobState(job.resume_state))
    except SunoBrowserError as exc:
        return fail("suno_resume_task", exc)
    worker.ensure_started()
    worker.wake()
    return ok("suno_resume_task", job_summary(job))


def register(mcp, job_service: JobService, settings: Settings, worker) -> None:
    @mcp.tool()
    async def suno_generate_music(
        prompt: str,
        instrumental: bool = False,
        require_approval: bool | None = None,
    ) -> dict:
        """Suno Simple 모드 음악 생성 Job을 등록한다."""
        return await generate_music(
            job_service, settings, worker, prompt, instrumental, require_approval
        )

    @mcp.tool()
    async def suno_generate_custom_music(
        title: str,
        lyrics: str,
        style: str,
        instrumental: bool = False,
        require_approval: bool | None = None,
    ) -> dict:
        """제목·가사·스타일을 지정한 Custom 생성 Job을 등록한다."""
        return await generate_custom_music(
            job_service, settings, worker,
            title, lyrics, style, instrumental, require_approval,
        )

    @mcp.tool()
    async def suno_approve_task(job_id: str) -> dict:
        """승인 대기 Job을 승인해 제출을 진행시킨다."""
        return await approve_task(job_service, worker, job_id)

    @mcp.tool()
    async def suno_resume_task(job_id: str) -> dict:
        """사용자 개입(로그인·CAPTCHA) 완료 후 Job을 중단 지점부터 재개한다."""
        return await resume_task(job_service, worker, job_id)
