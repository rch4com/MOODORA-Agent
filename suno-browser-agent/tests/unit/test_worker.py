import asyncio
import contextlib
import json

import pytest

from suno_browser_agent.application.app_context import AppContext
from suno_browser_agent.application.worker import JobWorker
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.types import JobState, JobType


def _ctx(tmp_path) -> AppContext:
    return AppContext.build(
        Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    )


class _FakeRuntimeForWorker:
    def __init__(self):
        self.interaction_lock = asyncio.Lock()
        self._running = False

    @property
    def running(self):
        return self._running

    def profile_locked_by_other(self):
        return False

    async def start(self):
        self._running = True

    async def page(self):
        return None


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    context = _ctx(tmp_path)
    monkeypatch.setattr(context, "runtime", _FakeRuntimeForWorker())
    return context


async def test_worker_parks_on_login_required(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module
    from suno_browser_agent.browser.pages.login_page import SessionProbe

    async def fake_probe(page, catalog):
        return SessionProbe("no", "login")

    monkeypatch.setattr(worker_module, "probe", fake_probe)
    worker = JobWorker(ctx, create_url="about:blank")
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.USER_ACTION_REQUIRED
    assert loaded.user_action_reason == "login"
    assert loaded.resume_state == "checking_login"


async def test_worker_advances_past_login_check_when_logged_in(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module
    from suno_browser_agent.browser.pages.login_page import SessionProbe

    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    async def fake_goto(page, url):
        return None

    monkeypatch.setattr(worker_module, "probe", fake_probe)
    monkeypatch.setattr(worker_module, "goto", fake_goto)

    # Mock CreatePage to avoid calling methods on None page (Task 6 now handles FILLING_FORM)
    from unittest.mock import AsyncMock

    class FakeCreatePage:
        def __init__(self, page, catalog):
            self.fill_prompt = AsyncMock()
            self.set_instrumental = AsyncMock()

    monkeypatch.setattr(worker_module, "CreatePage", FakeCreatePage)

    worker = JobWorker(ctx, create_url="about:blank")
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    # Task 6: approval_required defaults to True, so after filling form, parks at AWAITING_APPROVAL
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.AWAITING_APPROVAL


async def test_resumed_job_is_picked_up_by_run_loop(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module
    from unittest.mock import AsyncMock

    from suno_browser_agent.browser.pages.login_page import SessionProbe

    calls = {"n": 0}

    async def fake_probe(page, catalog):
        calls["n"] += 1
        if calls["n"] == 1:
            return SessionProbe("no", "captcha")
        return SessionProbe("yes", None)

    async def fake_goto(page, url):
        return None

    monkeypatch.setattr(worker_module, "probe", fake_probe)
    monkeypatch.setattr(worker_module, "goto", fake_goto)
    monkeypatch.setattr(
        worker_module, "CreatePage", lambda page, catalog: AsyncMock()
    )
    worker = JobWorker(ctx, create_url="about:blank")
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    assert ctx.repo.get(job.id).state == JobState.USER_ACTION_REQUIRED

    job = ctx.repo.get(job.id)
    ctx.job_service.transition(job, JobState(job.resume_state))

    worker.ensure_started()
    worker.wake()
    for _ in range(100):
        await asyncio.sleep(0.01)
        if ctx.repo.get(job.id).state == JobState.AWAITING_APPROVAL:
            break
    assert ctx.repo.get(job.id).state == JobState.AWAITING_APPROVAL
    worker._task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await worker._task


async def test_worker_fails_job_on_unexpected_error(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module

    async def boom_probe(page, catalog):
        raise RuntimeError("weird")

    monkeypatch.setattr(worker_module, "probe", boom_probe)
    worker = JobWorker(ctx, create_url="about:blank")
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.FAILED
    assert loaded.error_code == "NAVIGATION"


async def test_run_loop_survives_process_level_failure(ctx, monkeypatch):
    worker = JobWorker(ctx, create_url="about:blank")

    calls = {"n": 0}

    async def exploding_process(job):
        calls["n"] += 1
        raise RuntimeError("beyond process guard")

    monkeypatch.setattr(worker, "process", exploding_process)
    ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    worker.ensure_started()
    worker.wake()
    for _ in range(50):
        await asyncio.sleep(0.01)
        if calls["n"] >= 1:
            break
    assert calls["n"] >= 1
    assert not worker._task.done()  # 워커 태스크 생존
    worker._task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await worker._task


async def test_watch_schedules_poll_and_times_out(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module

    class _EmptyFeed:
        def __init__(self, page, catalog):
            pass

        async def card_ids(self):
            return []

        async def is_complete(self, card_id):
            return False

    monkeypatch.setattr(worker_module, "FeedPage", _EmptyFeed)
    worker = JobWorker(ctx, create_url="about:blank", poll_interval=0.01)
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        ctx.job_service.transition(job, s)
    ctx.job_service.mark_submit_attempted(job)
    ctx.job_service.transition(job, JobState.WAITING_FOR_GENERATION)

    # 1) 마감 전: 주차 + 폴 예약 (상태 유지)
    await worker.process(ctx.repo.get(job.id))
    assert ctx.repo.get(job.id).state == JobState.WAITING_FOR_GENERATION

    # 2) 마감 후: GenerationTimeoutError → FAILED
    past = "2000-01-01T00:00:00+00:00"
    stale = ctx.repo.get(job.id)
    stale.submit_attempted_at = past
    ctx.repo.save(stale)
    await worker.process(ctx.repo.get(job.id))
    failed = ctx.repo.get(job.id)
    assert failed.state == JobState.FAILED
    assert failed.error_code == "GENERATION_TIMEOUT"


async def test_waiting_job_polls_at_interval_not_tight_loop(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module

    calls = {"n": 0}

    class _CountingFeed:
        def __init__(self, page, catalog):
            pass

        async def card_ids(self):
            calls["n"] += 1
            return []

        async def is_complete(self, card_id):
            return False

    monkeypatch.setattr(worker_module, "FeedPage", _CountingFeed)
    worker = JobWorker(ctx, create_url="about:blank", poll_interval=0.05)
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        ctx.job_service.transition(job, s)
    ctx.job_service.mark_submit_attempted(job)
    ctx.job_service.transition(job, JobState.WAITING_FOR_GENERATION)

    async def _observe() -> None:
        worker.ensure_started()
        worker.wake()
        await asyncio.sleep(0.12)  # 폴 간격(0.05s)의 약 2배
        worker._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker._task

    await asyncio.wait_for(_observe(), timeout=2.0)
    assert 1 <= calls["n"] <= 5  # tight loop라면 수백 회가 된다


async def test_second_waiting_job_still_polled_after_first_advances(ctx, monkeypatch):
    """복수 WAITING Job 폴 체인 단절 회귀: A가 전진해도 B는 계속 폴링받아야 한다."""
    import suno_browser_agent.application.worker as worker_module

    class _CompleteFeed:
        def __init__(self, page, catalog):
            pass

        async def card_ids(self):
            return ["done-card"]

        async def is_complete(self, card_id):
            return True

        def download_link(self, card_id):
            raise AssertionError("download not expected in this test")

    checks = {"n": 0}

    class _NeverReadyFeed:
        def __init__(self, page, catalog):
            pass

        async def card_ids(self):
            checks["n"] += 1
            return []

        async def is_complete(self, card_id):
            return False

    worker = JobWorker(ctx, create_url="about:blank", poll_interval=0.02)

    def _park_two_waiting():
        jobs = []
        for _ in range(2):
            j = ctx.job_service.create_job(
                JobType.GENERATE, {"prompt": "x"}, approval_required=False
            )
            for s in (
                JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN,
                JobState.NAVIGATING, JobState.FILLING_FORM, JobState.SUBMITTING,
            ):
                ctx.job_service.transition(j, s)
            ctx.job_service.mark_submit_attempted(j)
            j.baseline_snapshot_json = json.dumps({"card_ids": []})
            ctx.repo.save(j)
            ctx.job_service.transition(j, JobState.WAITING_FOR_GENERATION)
            jobs.append(j)
        return jobs

    job_a, job_b = _park_two_waiting()

    # A는 완료로, B는 영원히 미완으로 응답하는 피드를 job_id로 분기
    def _feed_for(page, catalog):
        # oldest_first라 job_a가 먼저 소비됨; 완료 처리 후엔 job_b만 WAITING 잔존
        remaining = ctx.repo.list_jobs(
            state=JobState.WAITING_FOR_GENERATION, limit=5
        )
        if any(j.id == job_a.id for j in remaining):
            return _CompleteFeed(page, catalog)
        return _NeverReadyFeed(page, catalog)

    monkeypatch.setattr(worker_module, "FeedPage", _feed_for)
    # download는 완료 경로에서 필요 — _download_results가 job_a를 COMPLETED로.
    # 그러나 _CompleteFeed는 download_link에서 assert하므로, job_a는
    # RESULT_DETECTED까지만 가고 DOWNLOADING에서 실패→FAILED가 된다. 목적은
    # "job_a가 WAITING을 벗어난 뒤 job_b가 계속 폴링받는가"이므로 A의 최종
    # 상태는 무관하다. checks["n"]가 시간에 따라 증가하면 B가 계속 폴링받는 것.
    worker.ensure_started()
    worker.wake()
    await asyncio.sleep(0.2)
    before = checks["n"]
    await asyncio.sleep(0.1)
    after = checks["n"]
    worker._task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await worker._task
    assert after > before  # B가 재장전된 폴로 계속 검사받음


async def test_worker_notifies_on_user_action(ctx, monkeypatch):
    import suno_browser_agent.application.worker as worker_module
    from suno_browser_agent.browser.pages.login_page import SessionProbe

    events = []

    class _RecordingNotifier:
        def notify(self, title, message):
            events.append((title, message))

    async def fake_probe(page, catalog):
        return SessionProbe("no", "captcha")

    monkeypatch.setattr(worker_module, "probe", fake_probe)
    worker = JobWorker(ctx, create_url="about:blank", notifier=_RecordingNotifier())
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    assert any("조치" in t for t, _ in events)


# ── 실패 진단 아티팩트 (2차 요구사항 §21.3) ──────────────────────


class _DiagLocator:
    async def aria_snapshot(self):
        return "- button \"Create\""


class _DiagPage:
    url = "https://suno.com/create?session_token=topsecretvalue"

    def locator(self, selector):
        return _DiagLocator()

    async def screenshot(self, path, **kwargs):
        from pathlib import Path as _Path

        _Path(path).write_bytes(b"\x89PNG fake")


class _PageRuntime(_FakeRuntimeForWorker):
    async def page(self):
        return _DiagPage()


def _failing_probe_worker(ctx, monkeypatch, notifier=None):
    import suno_browser_agent.application.worker as worker_module
    from suno_browser_agent.core.exceptions import NavigationError

    async def boom_probe(page, catalog):
        raise NavigationError(
            "페이지 이동 실패: https://suno.com/create?session_token=topsecretvalue"
        )

    monkeypatch.setattr(worker_module, "probe", boom_probe)
    return JobWorker(ctx, create_url="about:blank", notifier=notifier)


async def test_failed_job_records_diagnostic_artifacts(ctx, monkeypatch):
    monkeypatch.setattr(ctx, "runtime", _PageRuntime())
    worker = _failing_probe_worker(ctx, monkeypatch)
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)

    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.FAILED
    assert loaded.diagnostic_id and loaded.diagnostic_id.startswith("diag_")

    dest = ctx.settings.diagnostics_dir / loaded.diagnostic_id
    assert (dest / "screenshot.png").stat().st_size > 0
    raw = (dest / "context.json").read_text(encoding="utf-8")
    context = json.loads(raw)
    assert "topsecretvalue" not in raw
    assert context["diagnostic_id"] == loaded.diagnostic_id
    assert context["job_id"] == job.id
    assert context["error_code"] == "NAVIGATION"
    assert context["current_step"] == "login"
    assert context["state"] == JobState.CHECKING_LOGIN.value
    assert context["app_version"] == loaded.app_version
    assert context["locator_catalog_version"] == ctx.catalog.version
    assert context["url"] == "https://suno.com/create?***"
    assert context["screenshot"] == "screenshot.png"
    assert context["captured_at"]


async def test_failure_event_carries_diagnostic_id(ctx, monkeypatch):
    monkeypatch.setattr(ctx, "runtime", _PageRuntime())
    worker = _failing_probe_worker(ctx, monkeypatch)
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)

    diagnostic_id = ctx.repo.get(job.id).diagnostic_id
    failure_events = [
        e
        for e in ctx.repo.events(job.id)
        if e["new_state"] == JobState.FAILED.value
    ]
    assert failure_events
    assert diagnostic_id in (failure_events[-1]["payload_json"] or "")


async def test_diagnostic_screenshot_flag_disables_capture(tmp_path, monkeypatch):
    ctx = AppContext.build(
        Settings(
            app_data_dir=tmp_path / "app",
            output_dir=tmp_path / "out",
            diagnostic_screenshot_on_failure=False,
        )
    )
    monkeypatch.setattr(ctx, "runtime", _PageRuntime())
    worker = _failing_probe_worker(ctx, monkeypatch)
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)

    loaded = ctx.repo.get(job.id)
    dest = ctx.settings.diagnostics_dir / loaded.diagnostic_id
    assert not (dest / "screenshot.png").exists()
    context = json.loads((dest / "context.json").read_text(encoding="utf-8"))
    assert "screenshot" not in context
    assert context["url"] == "https://suno.com/create?***"


async def test_diagnostics_capture_failure_does_not_hide_job_failure(ctx, monkeypatch):
    class _DeadRuntime(_FakeRuntimeForWorker):
        async def page(self):
            raise RuntimeError("browser gone")

    monkeypatch.setattr(ctx, "runtime", _DeadRuntime())
    worker = _failing_probe_worker(ctx, monkeypatch)
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)

    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.FAILED
    assert loaded.error_code == "NAVIGATION"
    assert loaded.diagnostic_id
    dest = ctx.settings.diagnostics_dir / loaded.diagnostic_id
    context = json.loads((dest / "context.json").read_text(encoding="utf-8"))
    assert context["error_code"] == "NAVIGATION"
    assert "url" not in context


async def test_diagnostics_skipped_when_browser_never_started(ctx, monkeypatch):
    async def boom_to_starting(job):
        raise RuntimeError("early failure")

    worker = JobWorker(ctx, create_url="about:blank")
    monkeypatch.setattr(worker, "_to_starting", boom_to_starting)
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)

    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.FAILED
    dest = ctx.settings.diagnostics_dir / loaded.diagnostic_id
    context = json.loads((dest / "context.json").read_text(encoding="utf-8"))
    assert "url" not in context  # 진단 때문에 브라우저를 기동하지 않는다
    assert not (dest / "screenshot.png").exists()
