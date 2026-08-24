import pytest

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.database import connect
from suno_browser_agent.persistence.repositories import JobRepository
from suno_browser_agent.tools.task_tools import cancel_task, get_task, job_summary, list_tasks


@pytest.fixture
def service(tmp_path):
    conn = connect(tmp_path / "tools.sqlite3")
    yield JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    conn.close()


def test_job_summary_exposes_diagnostic_id(service):
    """진단 ID는 사용자가 실패 자료를 찾는 유일한 열쇠다 (2차 요구사항 §20)."""
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    assert job_summary(job)["diagnostic_id"] is None
    job = service.transition(
        job, JobState.FAILED, diagnostic_id="diag_abc123"
    )
    assert job_summary(job)["diagnostic_id"] == "diag_abc123"


def test_job_summary_excludes_full_prompt(service):
    long_prompt = "비 오는 서울 " * 50
    job = service.create_job(JobType.GENERATE, {"prompt": long_prompt})
    summary = job_summary(job)
    assert len(summary["title"]) <= 40
    assert "request_json" not in summary
    assert summary["state"] == "queued"


async def test_get_task_returns_envelope(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await get_task(service, job.id)
    assert body["success"] is True
    assert body["data"]["id"] == job.id


async def test_get_task_missing_id(service):
    body = await get_task(service, "job_missing")
    assert body["success"] is False
    assert body["error"]["code"] == "JOB_NOT_FOUND"


async def test_list_tasks_filters_state(service):
    a = service.create_job(JobType.GENERATE, {"prompt": "a"})
    service.transition(a, JobState.STARTING_BROWSER)
    service.create_job(JobType.GENERATE, {"prompt": "b"})
    body = await list_tasks(service, state="queued")
    assert [j["title"] for j in body["data"]["jobs"]] == ["b"]


async def test_cancel_unsubmitted(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await cancel_task(service, job.id)
    assert body["success"] is True
    assert body["data"]["submitted"] is False
    assert service.repo.get(job.id).state == JobState.CANCELLED


def test_job_summary_includes_result_when_present(service):
    import json as _json

    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    job.result_json = _json.dumps({"output_dir": "/x", "downloaded": 2})
    service.repo.save(job)
    summary = job_summary(service.repo.get(job.id))
    assert summary["result"] == {"output_dir": "/x", "downloaded": 2}


def test_job_summary_result_none_when_absent(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    summary = job_summary(job)
    assert summary["result"] is None


async def test_cancel_completed_fails(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING, JobState.COMPLETED,
    ):
        service.transition(job, s)
    body = await cancel_task(service, job.id)
    assert body["success"] is False
    assert body["error"]["code"] == "INVALID_STATE_TRANSITION"
