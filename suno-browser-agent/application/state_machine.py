"""Job 상태 전환 규칙. 전환 수행 자체는 JobService가 담당한다."""

from core.exceptions import InvalidStateTransitionError
from core.types import JobState as S

TERMINAL_STATES = frozenset({S.COMPLETED, S.CANCELLED, S.FAILED})

# USER_ACTION_REQUIRED에서 복귀할 수 있는 파이프라인 상태
RESUMABLE_STATES = frozenset({
    S.CHECKING_LOGIN, S.NAVIGATING, S.FILLING_FORM, S.AWAITING_APPROVAL,
    S.SUBMITTING, S.WAITING_FOR_GENERATION, S.RESULT_DETECTED, S.DOWNLOADING,
})

_ALLOWED: dict[S, frozenset[S]] = {
    S.DRAFT: frozenset({S.QUEUED}),
    S.QUEUED: frozenset({S.STARTING_BROWSER}),
    S.STARTING_BROWSER: frozenset({S.CHECKING_LOGIN}),
    S.CHECKING_LOGIN: frozenset({S.NAVIGATING, S.USER_ACTION_REQUIRED}),
    S.NAVIGATING: frozenset({S.FILLING_FORM, S.USER_ACTION_REQUIRED}),
    S.FILLING_FORM: frozenset(
        {S.AWAITING_APPROVAL, S.SUBMITTING, S.USER_ACTION_REQUIRED}
    ),
    S.AWAITING_APPROVAL: frozenset({S.SUBMITTING, S.USER_ACTION_REQUIRED}),
    S.SUBMITTING: frozenset({S.WAITING_FOR_GENERATION, S.USER_ACTION_REQUIRED}),
    S.WAITING_FOR_GENERATION: frozenset(
        {S.RESULT_DETECTED, S.USER_ACTION_REQUIRED}
    ),
    S.RESULT_DETECTED: frozenset({S.DOWNLOADING, S.USER_ACTION_REQUIRED}),
    S.DOWNLOADING: frozenset({S.COMPLETED, S.USER_ACTION_REQUIRED}),
    S.USER_ACTION_REQUIRED: RESUMABLE_STATES,
    S.PAUSED: frozenset({S.QUEUED}),
}


def can_transition(old: S, new: S) -> bool:
    if old in TERMINAL_STATES:
        return False
    if new in (S.PAUSED, S.CANCELLED, S.FAILED):
        return True
    return new in _ALLOWED.get(old, frozenset())


def ensure_transition(old: S, new: S) -> None:
    if not can_transition(old, new):
        raise InvalidStateTransitionError(f"{old.value} -> {new.value}")
