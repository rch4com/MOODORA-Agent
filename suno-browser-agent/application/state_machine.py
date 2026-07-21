"""Job 상태 전환 규칙. 전환 수행 자체는 JobService가 담당한다.

결정 사항:
- 자기 전환 금지. CANCELLED는 모든 비터미널에서 허용.
- PAUSED는 활성 상태에서만(DRAFT·PAUSED 제외) — DRAFT는 시작 전이라 일시정지가 무의미.
- FAILED도 DRAFT·PAUSED에서는 불허 — PAUSED Job은 재개(QUEUED) 후에만 실패할 수 있다.
- PAUSED의 출구는 QUEUED(재개)·CANCELLED뿐.
"""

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
    if old in TERMINAL_STATES or old == new:
        return False
    if new is S.CANCELLED:
        return True
    if new is S.PAUSED:
        return old not in (S.DRAFT, S.PAUSED)
    if new is S.FAILED:
        return old not in (S.DRAFT, S.PAUSED)
    return new in _ALLOWED.get(old, frozenset())


def ensure_transition(old: S, new: S) -> None:
    if not can_transition(old, new):
        raise InvalidStateTransitionError(f"{old.value} -> {new.value}")
