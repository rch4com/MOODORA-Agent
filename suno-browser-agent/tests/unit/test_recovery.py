import pytest

from suno_browser_agent.application.app_context import AppContext
from suno_browser_agent.application.recovery_service import RecoveryService
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.types import JobState, JobType


@pytest.fixture
def ctx(tmp_path):
    return AppContext.build(
        Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    )


def _job_at(ctx, state):
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    path = [
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING,
    ]
    for s in path:
        ctx.job_service.transition(job, s)
        if s == state:
            return job
    return job


def test_submitting_job_goes_to_user_action_not_reclick(ctx):
    job = _job_at(ctx, JobState.SUBMITTING)
    report = RecoveryService(ctx.repo, ctx.job_service).recover()
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.USER_ACTION_REQUIRED
    assert loaded.user_action_reason == "submit_unknown"
    assert job.id in report["needs_investigation"]


def test_pre_submit_states_requeued(ctx):
    job = _job_at(ctx, JobState.FILLING_FORM)
    report = RecoveryService(ctx.repo, ctx.job_service).recover()
    assert ctx.repo.get(job.id).state == JobState.QUEUED
    assert job.id in report["requeued"]


def test_waiting_states_left_alone(ctx):
    job = _job_at(ctx, JobState.WAITING_FOR_GENERATION)
    RecoveryService(ctx.repo, ctx.job_service).recover()
    assert ctx.repo.get(job.id).state == JobState.WAITING_FOR_GENERATION


def test_context_exposes_recovery(ctx):
    assert isinstance(ctx.recovery, RecoveryService)


def test_approved_awaiting_job_clears_approval_on_requeue(ctx):
    from suno_browser_agent.persistence.models import utcnow

    job = _job_at(ctx, JobState.AWAITING_APPROVAL)
    job.approved_at = utcnow()
    ctx.repo.save(job)
    RecoveryService(ctx.repo, ctx.job_service).recover()
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.QUEUED
    assert loaded.approved_at is None  # 재실행 시 승인 게이트를 다시 거쳐야 함
