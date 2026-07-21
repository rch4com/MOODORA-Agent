from application.session_service import NullSessionService
from core.config import Settings
from core.server import build_server
from tools.session_tools import get_session_status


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
