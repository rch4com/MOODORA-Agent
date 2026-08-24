import json
from pathlib import Path

import pytest

from suno_browser_agent.application.app_context import AppContext
from suno_browser_agent.application.worker import JobWorker
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.types import JobState, JobType
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


class _ContractRuntime:
    """계약 테스트용: 실제 Playwright page를 워커에 공급한다."""

    def __init__(self, page):
        import asyncio

        self.interaction_lock = asyncio.Lock()
        self._page = page

    @property
    def running(self):
        return True

    def profile_locked_by_other(self):
        return False

    async def start(self):
        return None

    async def page(self):
        return self._page


@pytest.fixture
def ctx(tmp_path, browser_page, monkeypatch):
    import suno_browser_agent.application.worker as worker_module
    from suno_browser_agent.browser.pages.login_page import SessionProbe

    # Mock probe to skip login check on fixture page
    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    monkeypatch.setattr(worker_module, "probe", fake_probe)

    context = AppContext.build(
        Settings(
            app_data_dir=tmp_path / "app",
            output_dir=tmp_path / "out",
            # 깨진 다운로드 링크 테스트가 프로덕션 180s 타임아웃을 그대로
            # 물려받으면 expect_download() 대기가 분 단위로 늘어난다.
            # conftest의 page 기본 타임아웃(3s)과 맞춰 빠르게 유지한다.
            download_timeout_seconds=3,
        )
    )
    monkeypatch.setattr(context, "runtime", _ContractRuntime(browser_page))
    return context


async def test_simple_flow_submits_once_after_approval(ctx):
    worker = JobWorker(ctx, create_url=fixture_uri("create_form.html"))
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "비 오는 새벽 시티팝", "instrumental": True}
    )
    await worker.process(job)
    parked = ctx.repo.get(job.id)
    assert parked.state == JobState.AWAITING_APPROVAL  # 승인 대기 주차

    # 승인 후 이어서 처리
    from suno_browser_agent.persistence.models import utcnow

    job = ctx.repo.get(job.id)
    job.approved_at = utcnow()
    ctx.repo.save(job)
    await worker.process(job)

    done = ctx.repo.get(job.id)
    assert done.state == JobState.WAITING_FOR_GENERATION
    assert done.submit_attempted_at is not None
    page = await ctx.runtime.page()
    button = page.get_by_role("button", name="Create")
    assert await button.get_attribute("data-clicks") == "1"


async def test_custom_flow_fills_fields(ctx):
    worker = JobWorker(ctx, create_url=fixture_uri("create_form.html"))
    job = ctx.job_service.create_job(
        JobType.CUSTOM_GENERATE,
        {
            "title": "여름 저녁",
            "lyrics": "첫 줄\n둘째 줄",
            "style": "warm acoustic folk",
            "instrumental": False,
        },
        approval_required=False,
    )
    await worker.process(job)
    done = ctx.repo.get(job.id)
    assert done.state == JobState.WAITING_FOR_GENERATION
    page = await ctx.runtime.page()
    assert (
        await page.get_by_role("textbox", name="Lyrics").input_value()
        == "첫 줄\n둘째 줄"
    )


async def test_double_process_never_double_clicks(ctx):
    worker = JobWorker(ctx, create_url=fixture_uri("create_form.html"))
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    await worker.process(job)
    await worker.process(ctx.repo.get(job.id))  # 재호출 — 핸들러 없음 → 주차
    page = await ctx.runtime.page()
    button = page.get_by_role("button", name="Create")
    assert await button.get_attribute("data-clicks") == "1"


async def test_baseline_and_confirm_with_new_cards(ctx, browser_page):
    worker = JobWorker(ctx, create_url=fixture_uri("feed_generating.html"))
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    # 기준점 조작: 클릭 전 화면에는 old-1만 있었다고 가정하기 위해
    # feed_generating.html에는 old-1/new-1/new-2가 이미 있으므로,
    # 워커가 캡처한 기준점은 3개 전부가 된다 → 신규 없음 → WAITING 주차 유지.
    await worker.process(job)
    parked = ctx.repo.get(job.id)
    assert parked.state == JobState.WAITING_FOR_GENERATION
    assert parked.submit_confirmed is False
    baseline = json.loads(parked.baseline_snapshot_json)
    assert baseline["card_ids"] == ["old-1", "new-1", "new-2"]

    # 기준점을 old-1만으로 교체(클릭 후 new-1/new-2가 나타난 상황 모사)
    parked.baseline_snapshot_json = json.dumps({"card_ids": ["old-1"]})
    ctx.repo.save(parked)
    await worker.process(ctx.repo.get(job.id))
    watched = ctx.repo.get(job.id)
    assert watched.submit_confirmed is True  # 신규 카드 확인 → 제출 확정
    assert watched.state == JobState.WAITING_FOR_GENERATION  # 아직 Generating

    # 완료 화면으로 전환 후 재감시 → RESULT_DETECTED → 다운로드 → COMPLETED
    page = await ctx.runtime.page()
    await page.goto(fixture_uri("feed_complete.html"))
    await worker.process(ctx.repo.get(job.id))
    detected = ctx.repo.get(job.id)
    assert detected.state == JobState.COMPLETED
    result = json.loads(detected.result_json)
    assert result["new_card_ids"] == ["new-1", "new-2"]


async def test_full_pipeline_downloads_and_completes(ctx, browser_page, tmp_path):
    worker = JobWorker(ctx, create_url=fixture_uri("feed_complete.html"))
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        ctx.job_service.transition(job, s)
    ctx.job_service.mark_submit_attempted(job)
    job = ctx.repo.get(job.id)
    job.baseline_snapshot_json = json.dumps({"card_ids": ["old-1"]})
    ctx.repo.save(job)
    ctx.job_service.transition(job, JobState.WAITING_FOR_GENERATION)

    # Navigate to feed_complete.html before processing
    page = await ctx.runtime.page()
    await page.goto(fixture_uri("feed_complete.html"))

    await worker.process(ctx.repo.get(job.id))  # 감시 → RESULT_DETECTED → 다운로드 → COMPLETED
    done = ctx.repo.get(job.id)
    assert done.state == JobState.COMPLETED
    assert done.submit_confirmed is True
    result = json.loads(done.result_json)
    assert result["new_card_ids"] == ["new-1", "new-2"]
    out_dirs = list(ctx.settings.output_dir.iterdir())
    assert len(out_dirs) == 1
    files = {p.name for p in out_dirs[0].iterdir()}
    assert "manifest.json" in files and "request.json" in files
    assert sum(1 for f in files if f.startswith("result-")) == 2


async def test_partial_download_completes_with_warnings(ctx, browser_page, tmp_path):
    """항목별 격리: new-1 성공, new-2 실패 → completed_with_warnings"""
    worker = JobWorker(ctx, create_url=fixture_uri("feed_partial.html"))
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        ctx.job_service.transition(job, s)
    ctx.job_service.mark_submit_attempted(job)
    job = ctx.repo.get(job.id)
    job.baseline_snapshot_json = json.dumps({"card_ids": ["old-1"]})
    ctx.repo.save(job)
    ctx.job_service.transition(job, JobState.WAITING_FOR_GENERATION)

    page = await ctx.runtime.page()
    await page.goto(fixture_uri("feed_partial.html"))

    await worker.process(ctx.repo.get(job.id))
    done = ctx.repo.get(job.id)
    assert done.state == JobState.COMPLETED
    result = json.loads(done.result_json)
    assert result["completed_with_warnings"] is True
    assert result["downloaded"] == 1  # new-1만 성공
    # 실패 기록은 manifest에 저장됨
    out_dir = result["output_dir"]
    manifest = json.loads((Path(out_dir) / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest.get("warnings", [])) > 0  # new-2 실패 기록


async def test_all_downloads_fail_marks_job_failed(ctx, browser_page):
    """성공 0건: 모두 실패 → DownloadError → FAILED"""
    worker = JobWorker(ctx, create_url=fixture_uri("feed_all_broken.html"))
    job = ctx.job_service.create_job(
        JobType.GENERATE, {"prompt": "x"}, approval_required=False
    )
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
    ):
        ctx.job_service.transition(job, s)
    ctx.job_service.mark_submit_attempted(job)
    job = ctx.repo.get(job.id)
    job.baseline_snapshot_json = json.dumps({"card_ids": ["old-1"]})
    ctx.repo.save(job)
    ctx.job_service.transition(job, JobState.WAITING_FOR_GENERATION)

    page = await ctx.runtime.page()
    await page.goto(fixture_uri("feed_all_broken.html"))

    await worker.process(ctx.repo.get(job.id))
    failed = ctx.repo.get(job.id)
    assert failed.state == JobState.FAILED
    assert failed.error_code == "DOWNLOAD"
