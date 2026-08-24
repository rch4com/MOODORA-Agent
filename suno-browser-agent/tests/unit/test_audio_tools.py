import pytest

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.database import connect
from suno_browser_agent.persistence.models import utcnow
from suno_browser_agent.persistence.repositories import JobRepository
from suno_browser_agent.tools.audio_tools import (
    approve_task,
    generate_custom_music,
    generate_music,
    resume_task,
)


class _FakeWorker:
    def __init__(self):
        self.started = 0
        self.woken = 0

    def ensure_started(self):
        self.started += 1

    def wake(self):
        self.woken += 1


@pytest.fixture
def env(tmp_path):
    conn = connect(tmp_path / "audio.sqlite3")
    service = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    worker = _FakeWorker()
    yield service, settings, worker
    conn.close()


async def test_generate_music_enqueues_and_wakes(env):
    service, settings, worker = env
    body = await generate_music(service, settings, worker, prompt="rainy jazz")
    assert body["success"] is True
    assert body["data"]["state"] == "queued"
    assert body["data"]["approval_required"] is True  # settings 기본값
    assert worker.started == 1 and worker.woken == 1


async def test_generate_custom_respects_require_approval_override(env):
    service, settings, worker = env
    body = await generate_custom_music(
        service, settings, worker,
        title="t", lyrics="l", style="s", require_approval=False,
    )
    assert body["data"]["approval_required"] is False


async def test_approve_task_sets_timestamp_and_wakes(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL,
    ):
        service.transition(job, s)
    body = await approve_task(service, worker, job.id)
    assert body["success"] is True
    assert service.repo.get(job.id).approved_at is not None
    assert worker.woken == 1


async def test_approve_wrong_state_fails(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await approve_task(service, worker, job.id)
    assert body["success"] is False
    assert body["error"]["code"] == "INVALID_STATE_TRANSITION"


async def test_resume_task_returns_to_interruption_point(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(job, JobState.USER_ACTION_REQUIRED, reason="captcha")
    body = await resume_task(service, worker, job.id)
    assert body["success"] is True
    assert service.repo.get(job.id).state == JobState.CHECKING_LOGIN
    assert worker.woken == 1


async def test_resume_wrong_state_fails(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await resume_task(service, worker, job.id)
    assert body["success"] is False


async def test_resume_rejects_submit_unknown(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        service.transition(job, s)
    # 복구 경로 모사: SUBMITTING → USER_ACTION_REQUIRED(submit_unknown)
    service.transition(job, JobState.USER_ACTION_REQUIRED, reason="submit_unknown")
    assert service.repo.get(job.id).resume_state == "submitting"
    body = await resume_task(service, worker, job.id)
    assert body["success"] is False
    assert service.repo.get(job.id).state == JobState.USER_ACTION_REQUIRED


async def test_generate_music_envelopes_persistence_failure(tmp_path):
    from suno_browser_agent.core.config import Settings
    from suno_browser_agent.persistence.database import connect
    from suno_browser_agent.persistence.repositories import JobRepository

    conn = connect(tmp_path / "broken.sqlite3")
    service = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    settings = Settings(app_data_dir=tmp_path / "a", output_dir=tmp_path / "o")
    conn.close()
    body = await generate_music(service, settings, _FakeWorker(), prompt="x")
    assert body["success"] is False
    assert body["error"]["code"] == "PERSISTENCE"


async def test_approve_records_audit_event(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL,
    ):
        service.transition(job, s)
    await approve_task(service, worker, job.id)
    events = service.repo.events(job.id)
    assert events[-1]["event_type"] == "approved"
