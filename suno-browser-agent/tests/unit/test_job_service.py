import pytest

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.core.exceptions import (
    CaptchaRequiredError,
    InvalidStateTransitionError,
    SubmitStateUnknownError,
)
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.database import connect
from suno_browser_agent.persistence.repositories import JobRepository


@pytest.fixture
def service(tmp_path):
    conn = connect(tmp_path / "agent.sqlite3")
    yield JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    conn.close()


def test_create_job_lands_in_queued_with_events(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "city pop"})
    assert job.state == JobState.QUEUED
    events = service.repo.events(job.id)
    assert [e["event_type"] for e in events] == ["created", "state_changed"]


def test_invalid_transition_raises_and_keeps_state(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    with pytest.raises(InvalidStateTransitionError):
        service.transition(job, JobState.SUBMITTING)
    assert service.repo.get(job.id).state == JobState.QUEUED


def test_user_action_required_records_reason(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job,
        JobState.USER_ACTION_REQUIRED,
        reason="captcha",
        error=CaptchaRequiredError("verify"),
    )
    loaded = service.repo.get(job.id)
    assert loaded.requires_user_action is True
    assert loaded.user_action_reason == "captcha"
    assert loaded.error_code == "CAPTCHA_REQUIRED"


def test_submit_guard_blocks_unconfirmed_second_attempt(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.ensure_can_submit(job)  # 최초에는 통과
    service.mark_submit_attempted(job)
    with pytest.raises(SubmitStateUnknownError):
        service.ensure_can_submit(job)


def test_confirmed_submit_cannot_resubmit(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.mark_submit_attempted(job)
    service.confirm_submit(job)
    with pytest.raises(InvalidStateTransitionError):
        service.ensure_can_submit(job)


def test_completed_sets_completed_at(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for state in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING, JobState.COMPLETED,
    ):
        service.transition(job, state)
    assert service.repo.get(job.id).completed_at is not None


def test_error_fields_cleared_after_user_action_resolved(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job,
        JobState.USER_ACTION_REQUIRED,
        reason="captcha",
        error=CaptchaRequiredError("verify"),
    )
    service.transition(job, JobState.CHECKING_LOGIN)
    loaded = service.repo.get(job.id)
    assert loaded.error_code is None
    assert loaded.error_message is None
    assert loaded.requires_user_action is False


def test_transition_failure_restores_memory_state(tmp_path):
    from suno_browser_agent.persistence.database import connect
    from suno_browser_agent.persistence.repositories import JobRepository

    conn = connect(tmp_path / "atomic.sqlite3")
    svc = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    conn.close()
    from suno_browser_agent.core.exceptions import PersistenceError

    with pytest.raises(PersistenceError):
        svc.transition(job, JobState.STARTING_BROWSER)
    assert job.state == JobState.QUEUED
    assert job.started_at is None


def test_every_state_change_has_matching_event(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    events = service.repo.events(job.id)
    changes = [e for e in events if e["event_type"] == "state_changed"]
    assert [e["new_state"] for e in changes] == [
        "queued", "starting_browser", "checking_login",
    ]


from suno_browser_agent.application.state_machine import RESUMABLE_STATES

_PIPELINE_PATH = [
    JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
    JobState.FILLING_FORM, JobState.AWAITING_APPROVAL, JobState.SUBMITTING,
    JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
    JobState.DOWNLOADING,
]


def _walk_to(service, job, target):
    for state in _PIPELINE_PATH:
        service.transition(job, state)
        if state == target:
            return


@pytest.mark.parametrize(
    "origin", sorted(RESUMABLE_STATES, key=lambda s: s.value)
)
def test_resume_returns_only_to_interruption_point(service, origin):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    _walk_to(service, job, origin)
    service.transition(job, JobState.USER_ACTION_REQUIRED, reason="captcha")
    assert service.repo.get(job.id).resume_state == origin.value
    wrong = next(
        s for s in sorted(RESUMABLE_STATES, key=lambda s: s.value) if s != origin
    )
    with pytest.raises(InvalidStateTransitionError):
        service.transition(job, wrong)
    service.transition(job, origin)
    loaded = service.repo.get(job.id)
    assert loaded.state == origin
    assert loaded.resume_state is None


def test_resume_state_cleared_on_pause_exit(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(job, JobState.USER_ACTION_REQUIRED, reason="captcha")
    assert service.repo.get(job.id).resume_state == "checking_login"
    service.transition(job, JobState.PAUSED)
    assert service.repo.get(job.id).resume_state is None


def test_submit_mark_restores_on_persistence_failure(tmp_path):
    from suno_browser_agent.persistence.database import connect
    from suno_browser_agent.persistence.repositories import JobRepository

    conn = connect(tmp_path / "submit.sqlite3")
    svc = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    conn.close()
    from suno_browser_agent.core.exceptions import PersistenceError

    with pytest.raises(PersistenceError):
        svc.mark_submit_attempted(job)
    assert job.submit_attempted_at is None


def test_error_fields_preserved_on_failed_exit(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job, JobState.USER_ACTION_REQUIRED,
        reason="captcha", error=CaptchaRequiredError("verify"),
    )
    service.transition(job, JobState.FAILED)
    loaded = service.repo.get(job.id)
    assert loaded.error_code == "CAPTCHA_REQUIRED"


def test_error_fields_replaced_by_new_error_on_exit(service):
    from suno_browser_agent.core.exceptions import NavigationError

    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job, JobState.USER_ACTION_REQUIRED,
        reason="captcha", error=CaptchaRequiredError("verify"),
    )
    service.transition(job, JobState.CHECKING_LOGIN, error=NavigationError("nav"))
    loaded = service.repo.get(job.id)
    assert loaded.error_code == "NAVIGATION"
