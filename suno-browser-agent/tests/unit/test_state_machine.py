import pytest

from suno_browser_agent.application.state_machine import can_transition, ensure_transition
from suno_browser_agent.core.exceptions import InvalidStateTransitionError
from suno_browser_agent.core.types import JobState as S


def test_happy_path_transitions_are_allowed():
    order = [
        S.DRAFT, S.QUEUED, S.STARTING_BROWSER, S.CHECKING_LOGIN, S.NAVIGATING,
        S.FILLING_FORM, S.AWAITING_APPROVAL, S.SUBMITTING,
        S.WAITING_FOR_GENERATION, S.RESULT_DETECTED, S.DOWNLOADING, S.COMPLETED,
    ]
    for old, new in zip(order, order[1:]):
        ensure_transition(old, new)


def test_approval_can_be_skipped():
    assert can_transition(S.FILLING_FORM, S.SUBMITTING)


def test_terminal_states_have_no_exit():
    for terminal in (S.COMPLETED, S.CANCELLED, S.FAILED):
        assert not can_transition(terminal, S.QUEUED)
        assert not can_transition(terminal, S.FAILED)


def test_user_action_required_resumes_only_to_pipeline():
    assert can_transition(S.USER_ACTION_REQUIRED, S.SUBMITTING)
    assert can_transition(S.USER_ACTION_REQUIRED, S.CHECKING_LOGIN)
    assert not can_transition(S.USER_ACTION_REQUIRED, S.COMPLETED)


def test_any_active_state_can_pause_cancel_fail():
    assert can_transition(S.FILLING_FORM, S.FAILED)
    assert can_transition(S.QUEUED, S.CANCELLED)
    assert can_transition(S.WAITING_FOR_GENERATION, S.PAUSED)


def test_skipping_pipeline_stage_is_rejected():
    assert not can_transition(S.QUEUED, S.SUBMITTING)
    with pytest.raises(InvalidStateTransitionError):
        ensure_transition(S.QUEUED, S.SUBMITTING)


@pytest.mark.parametrize(
    "state", [S.QUEUED, S.PAUSED, S.COMPLETED, S.USER_ACTION_REQUIRED]
)
def test_self_transitions_rejected(state):
    assert not can_transition(state, state)


def test_draft_can_only_be_cancelled():
    assert can_transition(S.DRAFT, S.CANCELLED)
    assert not can_transition(S.DRAFT, S.PAUSED)
    assert not can_transition(S.DRAFT, S.FAILED)


def test_paused_resumes_or_cancels_only():
    assert can_transition(S.PAUSED, S.QUEUED)
    assert can_transition(S.PAUSED, S.CANCELLED)
    assert not can_transition(S.PAUSED, S.FAILED)
