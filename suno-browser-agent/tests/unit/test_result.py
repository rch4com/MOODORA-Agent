from suno_browser_agent.core.exceptions import CaptchaRequiredError
from suno_browser_agent.core.result import UserAction, fail, ok


def test_ok_envelope_shape():
    body = ok("suno_get_task", {"job_id": "job_x"})
    assert body == {
        "success": True,
        "tool": "suno_get_task",
        "data": {"job_id": "job_x"},
        "error": None,
        "requires_user_action": False,
        "user_action": None,
    }


def test_ok_defaults_to_empty_data():
    assert ok("suno_list_tasks")["data"] == {}


def test_fail_envelope_with_user_action():
    body = fail(
        "suno_generate_music",
        CaptchaRequiredError("Complete the verification in the opened Suno browser."),
        data={"job_id": "job_x"},
        user_action=UserAction(type="captcha", resume_tool="suno_resume_task"),
    )
    assert body["success"] is False
    assert body["error"] == {
        "code": "CAPTCHA_REQUIRED",
        "message": "Complete the verification in the opened Suno browser.",
    }
    assert body["requires_user_action"] is True
    assert body["user_action"] == {"type": "captcha", "resume_tool": "suno_resume_task"}
