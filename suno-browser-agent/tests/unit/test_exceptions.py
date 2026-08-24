from suno_browser_agent.core.exceptions import (
    CaptchaRequiredError,
    InvalidStateTransitionError,
    LoginRequiredError,
    PersistenceError,
    SubmitStateUnknownError,
    SunoBrowserError,
)


def test_code_is_upper_snake_of_class_name():
    assert CaptchaRequiredError().code == "CAPTCHA_REQUIRED"
    assert SubmitStateUnknownError().code == "SUBMIT_STATE_UNKNOWN"
    assert InvalidStateTransitionError().code == "INVALID_STATE_TRANSITION"
    assert PersistenceError().code == "PERSISTENCE"


def test_user_actionable_flags():
    assert CaptchaRequiredError().user_actionable is True
    assert LoginRequiredError().user_actionable is True
    assert SubmitStateUnknownError().user_actionable is True
    assert PersistenceError().user_actionable is False


def test_all_inherit_base():
    assert issubclass(CaptchaRequiredError, SunoBrowserError)
    assert issubclass(PersistenceError, SunoBrowserError)
