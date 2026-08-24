import pytest

from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.database import connect
from suno_browser_agent.persistence.models import Job
from suno_browser_agent.persistence.repositories import JobRepository


@pytest.fixture
def repo(tmp_path):
    conn = connect(tmp_path / "db" / "agent.sqlite3")
    yield JobRepository(conn)
    conn.close()


def make_job() -> Job:
    return Job.new(
        JobType.GENERATE,
        {"prompt": "rainy night jazz", "instrumental": True},
        approval_required=True,
        app_version="0.1.0",
        catalog_version="2026.07.1",
    )


def test_new_job_defaults():
    job = make_job()
    assert job.id.startswith("job_")
    assert job.state == JobState.DRAFT
    assert job.submit_confirmed is False
    assert '"prompt"' in job.request_json


def test_create_and_get_roundtrip(repo):
    job = make_job()
    repo.create_with_event(job)
    loaded = repo.get(job.id)
    assert loaded is not None
    assert loaded.id == job.id
    assert loaded.type == JobType.GENERATE
    assert loaded.state == JobState.DRAFT
    assert loaded.request_json == job.request_json
    assert loaded.approval_required is True


def test_get_missing_returns_none(repo):
    assert repo.get("job_missing") is None


def test_save_updates_state(repo):
    job = make_job()
    repo.create_with_event(job)
    job.state = JobState.QUEUED
    repo.save(job)
    assert repo.get(job.id).state == JobState.QUEUED


def test_events_sequence_is_append_only(repo):
    job = make_job()
    repo.create_with_event(job)
    repo.append_event(job.id, "created", None, JobState.DRAFT)
    repo.append_event(job.id, "state_changed", JobState.DRAFT, JobState.QUEUED)
    events = repo.events(job.id)
    assert [e["sequence"] for e in events] == [1, 2, 3]
    assert events[2]["old_state"] == "draft"
    assert events[2]["new_state"] == "queued"


def test_list_jobs_filters_by_state(repo):
    a, b = make_job(), make_job()
    repo.create_with_event(a)
    repo.create_with_event(b)
    b.state = JobState.QUEUED
    repo.save(b)
    queued = repo.list_jobs(state=JobState.QUEUED)
    assert [j.id for j in queued] == [b.id]
    assert len(repo.list_jobs()) == 2


def test_read_errors_wrapped_as_persistence_error(tmp_path):
    from suno_browser_agent.core.exceptions import PersistenceError
    conn = connect(tmp_path / "agent.sqlite3")
    repo = JobRepository(conn)
    conn.close()
    with pytest.raises(PersistenceError):
        repo.get("job_x")
    with pytest.raises(PersistenceError):
        repo.list_jobs()
    with pytest.raises(PersistenceError):
        repo.events("job_x")


def test_save_with_event_is_atomic_on_failure(tmp_path):
    conn = connect(tmp_path / "agent.sqlite3")
    repo = JobRepository(conn)
    job = make_job()
    repo.create_with_event(job)
    assert [e["event_type"] for e in repo.events(job.id)] == ["created"]
    conn.close()
    from suno_browser_agent.core.exceptions import PersistenceError
    from suno_browser_agent.core.types import JobState
    with pytest.raises(PersistenceError):
        repo.save_with_event(job, "state_changed", JobState.DRAFT, JobState.QUEUED)


import sqlite3 as _sqlite3


def test_connect_adds_resume_state_to_legacy_db(tmp_path):
    db_path = tmp_path / "db" / "agent.sqlite3"
    db_path.parent.mkdir(parents=True)
    legacy = _sqlite3.connect(db_path)
    legacy.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY)")
    legacy.commit()
    legacy.close()
    conn = connect(db_path)
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    assert "resume_state" in cols
    assert "diagnostic_id" in cols
    conn.close()


def test_list_jobs_oldest_first(repo):
    first, second = make_job(), make_job()
    repo.create_with_event(first)
    repo.create_with_event(second)
    oldest = repo.list_jobs(state=JobState.DRAFT, oldest_first=True)
    assert [j.id for j in oldest] == [first.id, second.id]
