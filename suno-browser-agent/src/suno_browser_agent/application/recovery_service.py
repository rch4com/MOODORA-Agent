"""재시작 복구 (스펙 §22.3). 재클릭 없이 상태만 안전화한다.

SUBMITTING은 제출 여부가 불확실하므로 절대 재클릭하지 않고 사용자 조사로 넘긴다.
제출 전 상태(브라우저 세션 소실)는 PAUSED 경유로 QUEUED에 되돌려 처음부터 재개한다.
WAITING 이후는 워커가 재기동 후 이어받는다.
"""

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.core.exceptions import SubmitStateUnknownError
from suno_browser_agent.core.types import JobState
from suno_browser_agent.persistence.repositories import JobRepository

_PRE_SUBMIT = (
    JobState.STARTING_BROWSER,
    JobState.CHECKING_LOGIN,
    JobState.NAVIGATING,
    JobState.FILLING_FORM,
    JobState.AWAITING_APPROVAL,
)


class RecoveryService:
    def __init__(self, repo: JobRepository, job_service: JobService):
        self._repo = repo
        self._svc = job_service

    def recover(self) -> dict:
        report = {"requeued": [], "needs_investigation": [], "user_action": []}

        for job in self._repo.list_jobs(state=JobState.SUBMITTING, limit=1000):
            self._svc.transition(
                job,
                JobState.USER_ACTION_REQUIRED,
                reason="submit_unknown",
                error=SubmitStateUnknownError(
                    f"{job.id}: 재시작 시 제출 여부 불확실 — 화면 확인 필요"
                ),
            )
            report["needs_investigation"].append(job.id)

        for state in _PRE_SUBMIT:
            for job in self._repo.list_jobs(state=state, limit=1000):
                # 재실행은 폼을 처음부터 다시 채우므로, 이전 승인은 무효다 —
                # 승인 게이트를 다시 거치도록 approved_at을 초기화한다.
                job.approved_at = None
                self._svc.transition(job, JobState.PAUSED)
                self._svc.transition(job, JobState.QUEUED)
                report["requeued"].append(job.id)

        for job in self._repo.list_jobs(
            state=JobState.USER_ACTION_REQUIRED, limit=1000
        ):
            if job.id not in report["needs_investigation"]:
                report["user_action"].append(job.id)

        return report
