"""Job 워커 (스펙 §3.1 동시 1개). 브라우저 상호작용의 유일한 실행자.

승인·개입은 Job을 '주차'시킨다 — approve/resume 도구가 상태를 되돌리고
wake()로 깨우면 워커가 이어서 처리한다. CAPTCHA·로그인은 판별만 하고
USER_ACTION_REQUIRED로 넘긴다(우회 금지, 스펙 §3.2).
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from suno_browser_agent.application.app_context import AppContext
from suno_browser_agent.application.manifest import sha256_of, write_outputs
from suno_browser_agent.browser.diagnostics import capture_page
from suno_browser_agent.browser.pages.base_page import goto
from suno_browser_agent.browser.pages.create_page import CreatePage
from suno_browser_agent.browser.pages.feed_page import FeedPage
from suno_browser_agent.browser.pages.login_page import probe
from suno_browser_agent.core.config import SUNO_CREATE_URL
from suno_browser_agent.core.exceptions import DownloadError, GenerationTimeoutError, NavigationError, SunoBrowserError
from suno_browser_agent.core.security import mask_text
from suno_browser_agent.core.types import JobState, JobType
from suno_browser_agent.notifications.base import Notifier
from suno_browser_agent.notifications.null import NullNotifier
from suno_browser_agent.persistence.models import Job, utcnow

logger = logging.getLogger(__name__)


class JobWorker:
    def __init__(self, ctx: AppContext, create_url: str = SUNO_CREATE_URL, poll_interval: float = 5.0, notifier: Notifier | None = None):
        self._ctx = ctx
        self._create_url = create_url
        self._poll_interval = poll_interval
        self._notifier = notifier or NullNotifier()
        self._poll_pending = False
        self._poll_due = True  # 초기 체크 허용
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._handlers = {
            JobState.QUEUED: self._to_starting,
            JobState.STARTING_BROWSER: self._start_browser,
            JobState.CHECKING_LOGIN: self._check_login,
            JobState.NAVIGATING: self._navigate,
            JobState.FILLING_FORM: self._fill_and_gate,
            JobState.AWAITING_APPROVAL: self._submit_if_approved,
            JobState.WAITING_FOR_GENERATION: self._watch_results,
            JobState.RESULT_DETECTED: self._to_downloading,
            JobState.DOWNLOADING: self._download_results,
        }

    # ── 수명 주기 ────────────────────────────────────────────────

    def ensure_started(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self.run())

    def wake(self) -> None:
        self._wake.set()

    async def run(self) -> None:
        while True:
            try:
                job = self._next_job()
                if job is None:
                    self._wake.clear()
                    await self._wake.wait()
                    continue
                await self.process(job)
                if (
                    not self._poll_pending
                    and self._ctx.repo.list_jobs(
                        state=JobState.WAITING_FOR_GENERATION, limit=1
                    )
                ):
                    self._schedule_poll()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - 워커 태스크는 죽지 않는다 (최후 방어)
                logger.exception("worker loop unexpected error")
                await asyncio.sleep(0.05)

    def _next_job(self) -> Job | None:
        queued = self._ctx.repo.list_jobs(state=JobState.QUEUED, limit=1, oldest_first=True)
        if queued:
            return queued[0]
        # resume 등으로 파이프라인 중간 상태에 복귀한 Job — 핸들러가 있는
        # 상태는 전부 재획득 대상이다 (QUEUED는 위에서, AWAITING_APPROVAL은
        # 승인 술어가 필요해 아래에서 별도 처리).
        for state in self._handlers:
            if state in (JobState.QUEUED, JobState.AWAITING_APPROVAL):
                continue
            if (
                state == JobState.WAITING_FOR_GENERATION
                and not self._poll_due
            ):
                continue  # 감시는 예약된 폴에서만 — tight loop 방지
            in_progress = self._ctx.repo.list_jobs(state=state, limit=1, oldest_first=True)
            if in_progress:
                if state == JobState.WAITING_FOR_GENERATION:
                    self._poll_due = False
                return in_progress[0]
        approved = [
            j
            for j in self._ctx.repo.list_jobs(
                state=JobState.AWAITING_APPROVAL, limit=20, oldest_first=True
            )
            if j.approved_at is not None
        ]
        return approved[0] if approved else None

    # ── 처리 ─────────────────────────────────────────────────────

    async def process(self, job: Job) -> None:
        svc = self._ctx.job_service
        try:
            while True:
                handler = self._handlers.get(job.state)
                if handler is None:
                    return  # 주차 (승인 대기·개입 대기·이후 계획 범위)
                before = job.state
                await handler(job)
                if job.state == before:
                    return  # 핸들러가 전진하지 못함 = 주차 (승인 대기 등)
        except SunoBrowserError as exc:
            diagnostic_id = await self._capture_diagnostics(job, exc)
            svc.transition(
                job, JobState.FAILED, error=exc, diagnostic_id=diagnostic_id
            )
            self._notifier.notify("생성 실패", str(exc.code))
        except Exception as exc:  # noqa: BLE001 - 워커는 죽지 않는다
            logger.exception("worker unexpected error job=%s", job.id)
            error = NavigationError(str(exc))
            diagnostic_id = await self._capture_diagnostics(job, error)
            svc.transition(
                job, JobState.FAILED, error=error, diagnostic_id=diagnostic_id
            )
            self._notifier.notify("생성 실패", "UNKNOWN")

    async def _capture_diagnostics(self, job: Job, error: SunoBrowserError) -> str:
        """실패 진단 자료를 남기고 diagnostic_id를 반환한다 (2차 요구사항 §21.3).

        수집 실패가 원인 예외를 가려서는 안 되므로 예외를 삼킨다. 진단 때문에
        브라우저를 새로 기동하지 않는다 — 이미 떠 있을 때만 화면을 읽는다.
        """
        diagnostic_id = f"diag_{uuid4().hex[:12]}"
        dest = self._ctx.settings.diagnostics_dir / diagnostic_id
        context = {
            "diagnostic_id": diagnostic_id,
            "job_id": job.id,
            "captured_at": utcnow(),
            "state": job.state.value,
            "current_step": job.current_step,
            "error_code": error.code,
            "error_message": mask_text(str(error)),
            "app_version": job.app_version,
            "locator_catalog_version": job.locator_catalog_version,
        }
        try:
            dest.mkdir(parents=True, exist_ok=True)
            self._write_context(dest, context)
            if self._ctx.runtime.running:
                async with self._ctx.runtime.interaction_lock:
                    page = await self._ctx.runtime.page()
                    context |= await capture_page(
                        page,
                        dest,
                        screenshot=self._ctx.settings.diagnostic_screenshot_on_failure,
                    )
                self._write_context(dest, context)
        except Exception:  # noqa: BLE001 - 진단 실패는 원인 예외를 가리지 않는다
            logger.exception(
                "diagnostics capture failed job=%s diagnostic_id=%s",
                job.id,
                diagnostic_id,
            )
            return diagnostic_id
        logger.info(
            "diagnostics captured job=%s diagnostic_id=%s error_code=%s",
            job.id,
            diagnostic_id,
            error.code,
        )
        return diagnostic_id

    @staticmethod
    def _write_context(dest: Path, context: dict) -> None:
        (dest / "context.json").write_text(
            json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    async def _to_starting(self, job: Job) -> None:
        self._ctx.job_service.transition(
            job, JobState.STARTING_BROWSER, current_step="browser"
        )

    async def _start_browser(self, job: Job) -> None:
        async with self._ctx.runtime.interaction_lock:
            await self._ctx.runtime.start()
        self._ctx.job_service.transition(
            job, JobState.CHECKING_LOGIN, current_step="login"
        )

    async def _check_login(self, job: Job) -> None:
        svc = self._ctx.job_service
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            result = await probe(page, self._ctx.catalog)
        if result.logged_in != "yes":
            svc.transition(
                job,
                JobState.USER_ACTION_REQUIRED,
                reason=result.user_action_reason or "login",
            )
            self._notifier.notify("사용자 조치 필요", result.user_action_reason or "login")
            return
        svc.transition(job, JobState.NAVIGATING, current_step="navigate")

    async def _navigate(self, job: Job) -> None:
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            await goto(page, self._create_url)
        self._ctx.job_service.transition(
            job, JobState.FILLING_FORM, current_step="fill"
        )

    async def _fill_and_gate(self, job: Job) -> None:
        svc = self._ctx.job_service
        request = json.loads(job.request_json)
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            create = CreatePage(page, self._ctx.catalog)
            if job.type == JobType.CUSTOM_GENERATE:
                await create.enable_custom_mode()
                await create.fill_custom_fields(
                    request.get("title", ""),
                    request.get("lyrics", ""),
                    request.get("style", ""),
                )
            else:
                await create.fill_prompt(request.get("prompt", ""))
            if request.get("instrumental"):
                await create.set_instrumental(True)
        if job.approval_required and job.approved_at is None:
            svc.transition(job, JobState.AWAITING_APPROVAL, current_step="approval")
            return
        await self._do_submit(job)

    async def _submit_if_approved(self, job: Job) -> None:
        if job.approved_at is None:
            return  # 주차 — 상태 불변으로 루프 탈출
        await self._do_submit(job)

    async def _do_submit(self, job: Job) -> None:
        """Create 1회 클릭 계약 (스펙 §5): SUBMITTING 선커밋 → 가드 → 표시 → 클릭."""
        svc = self._ctx.job_service
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            baseline = await FeedPage(page, self._ctx.catalog).card_ids()
        job.baseline_snapshot_json = json.dumps({"card_ids": baseline})
        svc.transition(job, JobState.SUBMITTING, current_step="submit")
        svc.ensure_can_submit(job)
        svc.mark_submit_attempted(job)
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            create = CreatePage(page, self._ctx.catalog)
            await create.click_create_once()
        svc.transition(
            job, JobState.WAITING_FOR_GENERATION, current_step="generation"
        )

    async def _watch_results(self, job: Job) -> None:
        svc = self._ctx.job_service
        baseline = set(
            json.loads(job.baseline_snapshot_json or "{}").get("card_ids", [])
        )
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            feed = FeedPage(page, self._ctx.catalog)
            current = await feed.card_ids()
            new_ids = [i for i in current if i not in baseline]
            complete = [i for i in new_ids if await feed.is_complete(i)]
        if new_ids and not job.submit_confirmed:
            svc.confirm_submit(job)
        if not new_ids or len(complete) < len(new_ids):
            if self._deadline_passed(job):
                raise GenerationTimeoutError(
                    f"{job.id}: 생성 대기 시간 초과"
                )
            self._schedule_poll()
            return  # 아직 — 상태 불변 주차
        job.result_json = json.dumps({"new_card_ids": new_ids})
        svc.transition(
            job, JobState.RESULT_DETECTED, current_step="result_detected"
        )

    def _deadline_passed(self, job: Job) -> bool:
        if job.submit_attempted_at is None:
            return False
        attempted = datetime.fromisoformat(job.submit_attempted_at)
        elapsed = (datetime.now(timezone.utc) - attempted).total_seconds()
        return elapsed > self._ctx.settings.generation_timeout_seconds

    def _schedule_poll(self) -> None:
        if self._poll_pending:
            return
        self._poll_pending = True

        def _fire() -> None:
            self._poll_pending = False
            self._poll_due = True
            self.wake()

        asyncio.get_running_loop().call_later(self._poll_interval, _fire)

    async def _to_downloading(self, job: Job) -> None:
        self._ctx.job_service.transition(
            job, JobState.DOWNLOADING, current_step="download"
        )

    async def _download_results(self, job: Job) -> None:
        svc = self._ctx.job_service
        new_ids = json.loads(job.result_json or "{}").get("new_card_ids", [])
        out_dir = (
            self._ctx.settings.output_dir
            / f"{job.created_at[:10]}_{job.id}"
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        downloads: list[dict] = []
        warnings: list[str] = []
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            feed = FeedPage(page, self._ctx.catalog)
            for index, card_id in enumerate(new_ids, start=1):
                try:
                    async with page.expect_download(
                        timeout=self._ctx.settings.download_timeout_seconds * 1000
                    ) as download_info:
                        await feed.download_link(card_id).click()
                    download = await download_info.value
                    suffix = Path(download.suggested_filename).suffix or ".mp3"
                    target = out_dir / f"result-{index:02d}{suffix}"
                    await download.save_as(target)
                    if target.stat().st_size <= 0:
                        target.unlink(missing_ok=True)
                        raise DownloadError(f"{card_id}: 빈 파일")
                    downloads.append({
                        "suno_id": card_id,
                        "file": target.name,
                        "size": target.stat().st_size,
                        "sha256": sha256_of(target),
                    })
                except Exception as exc:  # noqa: BLE001 - 항목별 격리
                    logger.exception("download failed card=%s", card_id)
                    warnings.append(f"{card_id}: {type(exc).__name__}")
        if not downloads:
            raise DownloadError(f"{job.id}: 다운로드 성공 0건")
        write_outputs(out_dir, job, downloads, warnings)
        result = {
            "new_card_ids": new_ids,
            "output_dir": str(out_dir),
            "downloaded": len(downloads),
        }
        if warnings:
            result["completed_with_warnings"] = True
        job.result_json = json.dumps(result, ensure_ascii=False)
        svc.transition(job, JobState.COMPLETED, current_step="done")
        self._notifier.notify("생성 완료", job.id)
