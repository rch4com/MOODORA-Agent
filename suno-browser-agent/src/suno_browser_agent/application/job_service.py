"""Job 생명주기 서비스. 상태 전환은 이 클래스의 transition()에서만 수행한다."""

import dataclasses

from suno_browser_agent.application.state_machine import ensure_transition, RESUMABLE_STATES
from suno_browser_agent.core.exceptions import (
    InvalidStateTransitionError,
    PersistenceError,
    SubmitStateUnknownError,
    SunoBrowserError,
)
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.models import Job, utcnow
from suno_browser_agent.persistence.repositories import JobRepository


class JobService:
    def __init__(self, repo: JobRepository, app_version: str, catalog_version: str):
        self.repo = repo
        self._app_version = app_version
        self._catalog_version = catalog_version

    def create_job(
        self,
        job_type: JobType,
        request: dict,
        approval_required: bool = True,
    ) -> Job:
        job = Job.new(
            job_type,
            request,
            approval_required=approval_required,
            app_version=self._app_version,
            catalog_version=self._catalog_version,
        )
        self.repo.create_with_event(job)
        return self.transition(job, JobState.QUEUED)

    def transition(
        self,
        job: Job,
        new_state: JobState,
        current_step: str | None = None,
        reason: str | None = None,
        error: SunoBrowserError | None = None,
        diagnostic_id: str | None = None,
    ) -> Job:
        ensure_transition(job.state, new_state)
        if (
            job.state == JobState.USER_ACTION_REQUIRED
            and new_state in RESUMABLE_STATES
            and job.resume_state is not None
            and new_state.value != job.resume_state
        ):
            raise InvalidStateTransitionError(
                f"{job.id}: 재개 목적지는 {job.resume_state}이어야 함"
                f" (요청: {new_state.value})"
            )
        snapshot = dataclasses.replace(job)
        old_state = job.state
        if (
            old_state == JobState.USER_ACTION_REQUIRED
            and error is None
            and new_state != JobState.FAILED
        ):
            job.error_code = None
            job.error_message = None
        job.state = new_state
        job.current_step = current_step or job.current_step
        job.requires_user_action = new_state == JobState.USER_ACTION_REQUIRED
        job.user_action_reason = reason if job.requires_user_action else None
        if new_state == JobState.USER_ACTION_REQUIRED:
            job.resume_state = old_state.value
        elif old_state == JobState.USER_ACTION_REQUIRED:
            job.resume_state = None
        if error is not None:
            job.error_code = error.code
            job.error_message = str(error)
        if diagnostic_id is not None:
            job.diagnostic_id = diagnostic_id
        if new_state == JobState.STARTING_BROWSER and job.started_at is None:
            job.started_at = utcnow()
        if new_state == JobState.COMPLETED:
            job.completed_at = utcnow()
        payload = {
            k: v
            for k, v in (("reason", reason), ("diagnostic_id", diagnostic_id))
            if v is not None
        }
        self._persist_restoring(job, snapshot, "state_changed", old_state, new_state, payload or None)
        return job

    def mark_submit_attempted(self, job: Job) -> Job:
        snapshot = dataclasses.replace(job)
        job.submit_attempted_at = utcnow()
        self._persist_restoring(job, snapshot, "submit_attempted", job.state, job.state)
        return job

    def confirm_submit(self, job: Job) -> Job:
        snapshot = dataclasses.replace(job)
        job.submit_confirmed = True
        self._persist_restoring(job, snapshot, "submit_confirmed", job.state, job.state)
        return job

    def _persist_restoring(
        self,
        job: Job,
        snapshot: Job,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None = None,
    ) -> None:
        try:
            self.repo.save_with_event(job, event_type, old_state, new_state, payload)
        except PersistenceError:
            for f in dataclasses.fields(job):
                setattr(job, f.name, getattr(snapshot, f.name))
            raise

    def ensure_can_submit(self, job: Job) -> None:
        """Create 클릭은 Job당 최대 1회 (스펙 §5, 2차 요구사항 §13)."""
        if job.submit_confirmed:
            raise InvalidStateTransitionError(
                f"{job.id}: 이미 제출이 확인된 작업은 재제출할 수 없음"
            )
        if job.submit_attempted_at is not None:
            raise SubmitStateUnknownError(
                f"{job.id}: 이전 제출 결과가 불명확하여 자동 재제출을 차단함"
            )
