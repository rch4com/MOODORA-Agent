from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.application.session_service import NullSessionService
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.server import build_server
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.persistence.database import connect
from suno_browser_agent.persistence.repositories import JobRepository
from suno_browser_agent.tools.session_tools import get_session_status


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


async def test_session_status_tool_registered(tmp_path):
    server = build_server(_settings(tmp_path))
    names = [t.name for t in await server.list_tools()]
    assert "suno_get_session_status" in names
    assert "suno_open_browser" in names
    assert "suno_list_capabilities" in names
    for name in (
        "suno_generate_music", "suno_generate_custom_music",
        "suno_approve_task", "suno_resume_task",
        "suno_get_task", "suno_list_tasks", "suno_cancel_task",
    ):
        assert name in names


async def test_build_server_recovers_submitting_job_without_browser(tmp_path):
    settings = _settings(tmp_path)
    conn = connect(settings.db_path)
    repo = JobRepository(conn)
    service = JobService(repo, app_version="0.1.0", catalog_version="2026.07.1")
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        service.transition(job, s)
    conn.close()

    # sessions=None -> 실조립 분기. 브라우저 프로세스는 기동하지 않고
    # (BrowserRuntime은 지연 기동) 복구만 즉시 수행되어야 한다.
    server = build_server(settings)
    names = [t.name for t in await server.list_tools()]
    assert "suno_generate_music" in names

    conn2 = connect(settings.db_path)
    recovered = JobRepository(conn2).get(job.id)
    conn2.close()
    assert recovered.state == JobState.USER_ACTION_REQUIRED
    assert recovered.resume_state == "submitting"
    assert recovered.error_code == "SUBMIT_STATE_UNKNOWN"


async def test_get_session_status_envelope():
    body = await get_session_status(NullSessionService())
    assert body == {
        "success": True,
        "tool": "suno_get_session_status",
        "data": {
            "browser_running": False,
            "logged_in": "unknown",
            "requires_user_action": False,
            "profile_locked": False,
        },
        "error": None,
        "requires_user_action": False,
        "user_action": None,
    }
