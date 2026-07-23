# SP-A MySuno Browser Agent — Plan 6/7: 결과 감시와 다운로드 (Results & Download)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create 클릭 **전** 결과 카드 기준점을 캡처하고, WAITING_FOR_GENERATION에서 신규 카드를 감시(타이머 self-wake 폴링)해 `submit_confirmed`를 설정하며, 완료된 결과를 전부 다운로드(SHA-256·Manifest·부분 실패 경고)해 Job을 COMPLETED까지 완주시킨다. 스펙 §5의 완료 조건(파일 존재·크기>0·SHA-256·Manifest — 미리듣기 URL만으로 완료 처리 금지)을 구현한다.

**Architecture:** 워커 핸들러 모델을 그대로 확장한다 — `_handlers`에 WAITING_FOR_GENERATION/RESULT_DETECTED/DOWNLOADING을 추가하면 Plan 5의 `_next_job` 핸들러 파생 스캔이 자동 추종한다. 감시는 "1회 검사 후 상태 불변 주차 + `loop.call_later`(self-wake)" 패턴으로 이벤트 루프를 점유하지 않는다. FeedPage는 카드 판독·다운로드 링크만 담당한다.

**Tech Stack:** 기존과 동일. **Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`

## Plan 5 최종 리뷰 선행 태스크 반영 지도와 스펙 오너 결정

| 선행 항목 | 반영 |
|---|---|
| #1 _next_job 확장 확인 | 반영됨(f3b10f5) — 핸들러 추가만으로 WAITING 스캔 자동 |
| #2 결과 감시 핸들러 + 타이머 self-wake | Task 4, 5 |
| #3 기준점을 클릭 전 캡처 | Task 4 (`_do_submit` 수정) |
| #4 submit_confirmed 설정 | Task 4 |
| #5 approvals·capability_snapshots 영속화 | Task 1 — **결정**: approve는 `save_with_event(job, "approved", ...)`로 전환해 job_events가 감사 로그가 된다(스펙 §8 approvals 전용 테이블은 job_events로 충족 — 별도 테이블은 YAGNI). capability_snapshots 테이블은 실소비자가 생길 때(Plan 7 재평가)로 이관 |
| #6 기동 시 ensure_started + wake | **결정**: build_server 시점엔 이벤트 루프가 없어 불가 — 현행 lazy 기동(도구 호출 시) 유지, 재시작 복구는 Plan 7의 명시 범위(§22.3) |
| #7 M-1(FIFO)·M-2(run 최후 방어)·M-4(가드 확장) | Task 1, 2 (M-3 tools→persistence 하향 import는 무해 — 무시 결정) |

## Global Constraints

- Plan 1~5의 Global Constraints 전부 승계. **TDD 증거 Tee-Object 캡처 필수, 캡처 txt 편집 절대 금지.**
- 완료 조건(스펙 §5): 결과 파일 존재 + 크기>0 + SHA-256 + Manifest 저장이 전부 충족되어야 COMPLETED. 일부 결과 실패 시 `completed_with_warnings`를 result_json에 표시하되 1개 이상 성공이면 COMPLETED.
- 다운로드는 화면의 공식 다운로드 요소 + Playwright Download 이벤트만 사용 — 내부 CDN URL 추출 금지(2차 요구사항 §16.1).
- Manifest·로그에 Cookie·토큰 금지. request.json은 로컬 파일로 전문 저장(사용자 소유 디스크 — 스펙 §16.3 구조), Job 도구 응답에는 여전히 전문 미포함.
- 실제 Suno 접속 자동 테스트 금지 — 카드·다운로드는 fixture(data: URI 다운로드 링크)로 검증.

---

### Task 1: approve 감사 이벤트·FIFO 소비·워커 최후 방어

**Files:**
- Modify: `suno-browser-agent/persistence/repositories.py` (`list_jobs`에 `oldest_first: bool = False` 추가)
- Modify: `suno-browser-agent/application/worker.py` (`_next_job` FIFO + `run()` 최후 방어)
- Modify: `suno-browser-agent/tools/audio_tools.py` (approve를 save_with_event로)
- Test: `tests/unit/test_repositories.py`, `tests/unit/test_worker.py`, `tests/unit/test_audio_tools.py` (각 추가)

**Interfaces:**
- `list_jobs(state=None, limit=20, oldest_first=False)` — True면 `ORDER BY created_at ASC, id ASC`(동률 초 결정성). 기존 호출 무영향.
- `_next_job`의 모든 `list_jobs` 호출이 `oldest_first=True` — 먼저 등록한 Job 우선.
- `run()` 루프 본문을 try로 감싸 `process` 밖 예외(FAILED 전환 실패 등)에도 워커 태스크가 죽지 않게 — 예외는 `logger.exception` 후 다음 루프.
- `approve_task`: `repo.save(job)` → `repo.save_with_event(job, "approved", job.state, job.state)` — 승인 감사 이벤트.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_repositories.py` 끝에:

```python
def test_list_jobs_oldest_first(repo):
    first, second = make_job(), make_job()
    repo.create_with_event(first)
    repo.create_with_event(second)
    oldest = repo.list_jobs(state=JobState.DRAFT, oldest_first=True)
    assert [j.id for j in oldest] == [first.id, second.id]
```

`tests/unit/test_audio_tools.py` 끝에:

```python
async def test_approve_records_audit_event(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL,
    ):
        service.transition(job, s)
    await approve_task(service, worker, job.id)
    events = service.repo.events(job.id)
    assert events[-1]["event_type"] == "approved"
```

`tests/unit/test_worker.py` 끝에:

```python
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
```

주의: 이 테스트는 process가 계속 던지므로 같은 QUEUED Job을 재시도하며 회전할 수 있다 — `run()` 방어 구현에서 예외 후 `await asyncio.sleep(0.05)` 백오프를 넣어 스핀을 방지하라(아래 Step 3).

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_audio_tools.py tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-1-red.txt"`
Expected: oldest_first TypeError, approved 이벤트 부재, run 루프 태스크 사망 중 일부/전부 FAIL

- [ ] **Step 3: 최소 구현**

`persistence/repositories.py` `list_jobs` 교체:

```python
    def list_jobs(
        self,
        state: JobState | None = None,
        limit: int = 20,
        oldest_first: bool = False,
    ) -> list[Job]:
        order = "ASC, id ASC" if oldest_first else "DESC"
        try:
            if state is None:
                rows = self._conn.execute(
                    f"SELECT * FROM jobs ORDER BY created_at {order} LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"SELECT * FROM jobs WHERE state = ? "
                    f"ORDER BY created_at {order} LIMIT ?",
                    (state.value, limit),
                ).fetchall()
            return [self._to_job(r) for r in rows]
        except sqlite3.Error as e:
            raise PersistenceError(f"job list 실패: {e}") from e
```

`application/worker.py`: `_next_job`의 세 `list_jobs` 호출에 `oldest_first=True` 추가. `run()`을 교체:

```python
    async def run(self) -> None:
        while True:
            try:
                job = self._next_job()
                if job is None:
                    self._wake.clear()
                    await self._wake.wait()
                    continue
                await self.process(job)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - 워커 태스크는 죽지 않는다 (최후 방어)
                logger.exception("worker loop unexpected error")
                await asyncio.sleep(0.05)
```

`tools/audio_tools.py` `approve_task`: `job_service.repo.save(job)` → `job_service.repo.save_with_event(job, "approved", job.state, job.state)`.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_audio_tools.py tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-1-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-1-full.txt"`

```powershell
git add suno-browser-agent/persistence/repositories.py suno-browser-agent/application/worker.py suno-browser-agent/tools/audio_tools.py suno-browser-agent/tests/unit/test_repositories.py suno-browser-agent/tests/unit/test_audio_tools.py suno-browser-agent/tests/unit/test_worker.py
git commit -m "fix(sp-a): 승인 감사 이벤트와 FIFO 소비 추가"
```

---

### Task 2: 아키텍처 가드 확장

**Files:**
- Modify: `suno-browser-agent/tests/unit/test_architecture.py`

**Interfaces:** 계층 규율 3개를 AST로 영구 고정: browser→application 금지(기존), tools→browser·playwright 금지(신규), browser→tools 금지(신규).

- [ ] **Step 1: 실패하는… 아니, 이 태스크는 회귀 고정이다** — 현재 위반 0건이므로 테스트는 즉시 GREEN이어야 한다. RED 단계 대신 "가드가 실제로 탐지함"을 증명하라: 테스트 추가 후, `tools/task_tools.py` 맨 위에 임시로 `import browser.runtime  # guard-check`를 넣고 실행해 FAIL을 캡처(p6-task-2-red.txt)한 뒤 임시 줄을 제거하고 GREEN을 캡처한다. **임시 줄이 커밋되지 않도록 git diff로 확인하라.**

`tests/unit/test_architecture.py` 끝에 추가:

```python
TOOLS_DIR = BROWSER_DIR.parent / "tools"


def test_tools_layer_never_imports_browser_or_playwright():
    violations = []
    for py_file in TOOLS_DIR.rglob("*.py"):
        for module in _imported_modules(py_file):
            if (
                module == "browser"
                or module.startswith("browser.")
                or module == "playwright"
                or module.startswith("playwright.")
            ):
                violations.append(f"{py_file.name}: {module}")
    assert violations == []


def test_browser_layer_never_imports_tools():
    violations = []
    for py_file in BROWSER_DIR.rglob("*.py"):
        for module in _imported_modules(py_file):
            if module == "tools" or module.startswith("tools."):
                violations.append(f"{py_file.name}: {module}")
    assert violations == []
```

- [ ] **Step 2·3: 탐지 증명 캡처(RED — 임시 위반 주입) → 제거 후 GREEN 캡처**

Run(주입 상태): `python -m pytest tests/unit/test_architecture.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-2-red.txt"`
Run(제거 후): `python -m pytest tests/unit/test_architecture.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-2-green.txt"`

- [ ] **Step 4: 전체 스위트 후 커밋** (`git status`로 임시 줄 미포함 확인)

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-2-full.txt"`

```powershell
git add suno-browser-agent/tests/unit/test_architecture.py
git commit -m "test(sp-a): 계층 가드를 tools·browser로 확장"
```

---

### Task 3: FeedPage와 결과 카드 Fixture

**Files:**
- Modify: `suno-browser-agent/resources/locators/suno.default.json` (feed 페이지 추가)
- Create: `suno-browser-agent/browser/pages/feed_page.py`
- Create: `tests/fixtures/feed_generating.html`, `tests/fixtures/feed_complete.html`
- Test: `tests/contract/test_feed_page.py` (신규)

**Interfaces:**
- 카탈로그 `feed.song_cards`: `[{"by": "css", "value": "article[data-song-id]"}]` (카드는 다중 매치가 본질이라 css 직접 사용 — find()의 단일 매치 규약 대상 아님. 값은 Plan 7 실측 교정 대상)
- `FeedPage(page, catalog)`: `async card_ids() -> list[str]`, `async is_complete(card_id) -> bool`(카드 내 Download 링크 존재), `download_link(card_id) -> Locator`
- Task 4·6의 워커 감시·다운로드가 사용.

- [ ] **Step 1: Fixture와 실패하는 테스트 작성**

`tests/fixtures/feed_generating.html`:

```html
<!DOCTYPE html>
<html><body>
  <main>
    <textarea aria-label="Song description"></textarea>
    <button>Create</button>
    <section aria-label="Song list">
      <article data-song-id="old-1"><h3>Old song</h3>
        <a download="old-1.mp3" href="data:audio/mpeg;base64,SUQzBAA=">Download</a>
      </article>
      <article data-song-id="new-1"><h3>New song A</h3><p>Generating...</p></article>
      <article data-song-id="new-2"><h3>New song B</h3><p>Generating...</p></article>
    </section>
  </main>
</body></html>
```

`tests/fixtures/feed_complete.html` (동일 구조 — new-1/new-2에도 Download 링크, Generating 문구 제거):

```html
<!DOCTYPE html>
<html><body>
  <main>
    <textarea aria-label="Song description"></textarea>
    <button>Create</button>
    <section aria-label="Song list">
      <article data-song-id="old-1"><h3>Old song</h3>
        <a download="old-1.mp3" href="data:audio/mpeg;base64,SUQzBAA=">Download</a>
      </article>
      <article data-song-id="new-1"><h3>New song A</h3>
        <a download="new-1.mp3" href="data:audio/mpeg;base64,SUQzBAAAAAAAI1RJVDI=">Download</a>
      </article>
      <article data-song-id="new-2"><h3>New song B</h3>
        <a download="new-2.mp3" href="data:audio/mpeg;base64,SUQzBAAAAAAAI1RJVDM=">Download</a>
      </article>
    </section>
  </main>
</body></html>
```

`tests/contract/test_feed_page.py`:

```python
import pytest

from browser.locator_catalog import LocatorCatalog
from browser.pages.feed_page import FeedPage
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def test_card_ids_lists_all_cards(browser_page, catalog):
    await browser_page.goto(fixture_uri("feed_generating.html"))
    feed = FeedPage(browser_page, catalog)
    assert await feed.card_ids() == ["old-1", "new-1", "new-2"]


async def test_is_complete_requires_download_link(browser_page, catalog):
    await browser_page.goto(fixture_uri("feed_generating.html"))
    feed = FeedPage(browser_page, catalog)
    assert await feed.is_complete("old-1") is True
    assert await feed.is_complete("new-1") is False


async def test_complete_fixture_all_downloadable(browser_page, catalog):
    await browser_page.goto(fixture_uri("feed_complete.html"))
    feed = FeedPage(browser_page, catalog)
    assert await feed.is_complete("new-1") is True
    assert await feed.is_complete("new-2") is True
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_feed_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-3-red.txt"`

- [ ] **Step 3: 최소 구현**

카탈로그 pages에 추가:

```json
    "feed": {
      "song_cards": [
        {"by": "css", "value": "article[data-song-id]"}
      ]
    }
```

`browser/pages/feed_page.py`:

```python
"""결과 카드 피드 판독 (스펙 §5 결과 탐지). 판독·다운로드 링크만 담당한다.

미리듣기 존재만으로 완료 처리하지 않는다 — Download 요소가 완료의 증거다.
"""

from playwright.async_api import Locator, Page

from browser.locator_catalog import LocatorCatalog
from browser.pages.base_page import resolve


class FeedPage:
    def __init__(self, page: Page, catalog: LocatorCatalog):
        self._page = page
        self._catalog = catalog

    def _cards(self) -> Locator:
        spec = self._catalog.candidates("feed", "song_cards")[0]
        return resolve(self._page, spec)

    async def card_ids(self) -> list[str]:
        cards = self._cards()
        ids: list[str] = []
        for index in range(await cards.count()):
            card_id = await cards.nth(index).get_attribute("data-song-id")
            if card_id:
                ids.append(card_id)
        return ids

    def _card(self, card_id: str) -> Locator:
        return self._page.locator(f'article[data-song-id="{card_id}"]')

    async def is_complete(self, card_id: str) -> bool:
        link = self._card(card_id).get_by_role("link", name="Download")
        return await link.count() > 0

    def download_link(self, card_id: str) -> Locator:
        return self._card(card_id).get_by_role("link", name="Download")
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_feed_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-3-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-3-full.txt"`

```powershell
git add suno-browser-agent/resources/locators/suno.default.json suno-browser-agent/browser/pages/feed_page.py suno-browser-agent/tests/fixtures/feed_generating.html suno-browser-agent/tests/fixtures/feed_complete.html suno-browser-agent/tests/contract/test_feed_page.py
git commit -m "feat(sp-a): 결과 카드 피드 판독 추가"
```

---

### Task 4: 클릭 전 기준점 캡처와 신규 카드 확인

**Files:**
- Modify: `suno-browser-agent/application/worker.py`
- Test: `tests/contract/test_worker_flow.py` (추가)

**Interfaces:**
- `_do_submit`: 클릭 **전**(SUBMITTING 전환 전) `FeedPage.card_ids()`를 캡처해 `job.baseline_snapshot_json = json.dumps({"card_ids": [...]})` — SUBMITTING 전환의 save_with_event가 함께 영속화.
- `_handlers[WAITING_FOR_GENERATION] = _watch_results` 추가(이 태스크 범위: **1회 검사** — 신규 카드가 있으면 `confirm_submit`, 전부 완료면 result_json에 `{"new_card_ids": [...]}` 기록 후 RESULT_DETECTED 전진; 미완이면 상태 불변 주차. 타이머 재시도는 Task 5).
- 스펙 §5: 신규 카드 확인 시점에 `submit_confirmed=true`.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/contract/test_worker_flow.py` 끝에 (기존 `_ContractRuntime`·`ctx` 재사용):

```python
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

    # 완료 화면으로 전환 후 재감시 → RESULT_DETECTED
    page = await ctx.runtime.page()
    await page.goto(fixture_uri("feed_complete.html"))
    await worker.process(ctx.repo.get(job.id))
    detected = ctx.repo.get(job.id)
    assert detected.state == JobState.RESULT_DETECTED
    assert json.loads(detected.result_json)["new_card_ids"] == ["new-1", "new-2"]
```

(파일 상단에 `import json` 추가.)

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_worker_flow.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-4-red.txt"`

- [ ] **Step 3: 최소 구현**

`application/worker.py` — import에 `from browser.pages.feed_page import FeedPage` 추가. `_handlers`에 `JobState.WAITING_FOR_GENERATION: self._watch_results` 추가. `_do_submit`의 SUBMITTING 전환 직전에 기준점 캡처 삽입:

```python
    async def _do_submit(self, job: Job) -> None:
        svc = self._ctx.job_service
        async with self._ctx.runtime.interaction_lock:
            page = await self._ctx.runtime.page()
            baseline = await FeedPage(page, self._ctx.catalog).card_ids()
        job.baseline_snapshot_json = json.dumps({"card_ids": baseline})
        svc.transition(job, JobState.SUBMITTING, current_step="submit")
        ...(이하 기존 그대로)
```

`_watch_results` 추가:

```python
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
            return  # 아직 — 상태 불변 주차 (재시도 타이머는 Task 5)
        job.result_json = json.dumps({"new_card_ids": new_ids})
        svc.transition(
            job, JobState.RESULT_DETECTED, current_step="result_detected"
        )
```

주의: `confirm_submit`은 상태를 바꾸지 않으므로 "상태 불변 주차" 가드에 걸려 루프가 반환한다 — 의도된 동작(다음 wake에서 재검사).

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_worker_flow.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-4-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-4-full.txt"`

```powershell
git add suno-browser-agent/application/worker.py suno-browser-agent/tests/contract/test_worker_flow.py
git commit -m "feat(sp-a): 클릭 전 기준점과 신규 카드 확인 추가"
```

---

### Task 5: 타이머 self-wake 폴링과 생성 타임아웃

**Files:**
- Modify: `suno-browser-agent/application/worker.py`
- Test: `tests/unit/test_worker.py` (추가)

**Interfaces:**
- `JobWorker(ctx, create_url=..., poll_interval: float = 5.0)` — WAITING 주차 시 `loop.call_later(poll_interval, self.wake)`로 재감시 예약.
- 타임아웃: `submit_attempted_at + settings.generation_timeout_seconds` 초과 시 `GenerationTimeoutError` → 기존 process 예외 경로로 FAILED.
- `_watch_results`의 "아직" 반환 직전에 `_deadline_passed(job)` 검사와 `_schedule_poll()` 호출.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_worker.py` 끝에:

```python
async def test_watch_schedules_poll_and_times_out(ctx, monkeypatch):
    import application.worker as worker_module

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
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-5-red.txt"`

- [ ] **Step 3: 최소 구현**

`application/worker.py` — import에 `from datetime import datetime, timezone`, `from core.exceptions import GenerationTimeoutError, NavigationError, SunoBrowserError`(기존 라인 확장). `__init__` 시그니처에 `poll_interval: float = 5.0` 추가(`self._poll_interval = poll_interval`). `_watch_results`의 "아직" 분기 교체:

```python
        if not new_ids or len(complete) < len(new_ids):
            if self._deadline_passed(job):
                raise GenerationTimeoutError(
                    f"{job.id}: 생성 대기 시간 초과"
                )
            self._schedule_poll()
            return
```

메서드 추가:

```python
    def _deadline_passed(self, job: Job) -> bool:
        if job.submit_attempted_at is None:
            return False
        attempted = datetime.fromisoformat(job.submit_attempted_at)
        elapsed = (datetime.now(timezone.utc) - attempted).total_seconds()
        return elapsed > self._ctx.settings.generation_timeout_seconds

    def _schedule_poll(self) -> None:
        asyncio.get_running_loop().call_later(self._poll_interval, self.wake)
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-5-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-5-full.txt"`

```powershell
git add suno-browser-agent/application/worker.py suno-browser-agent/tests/unit/test_worker.py
git commit -m "feat(sp-a): 감시 폴링과 생성 타임아웃 추가"
```

---

### Task 6: 다운로드·SHA-256·Manifest·완주

**Files:**
- Modify: `suno-browser-agent/application/worker.py`
- Create: `suno-browser-agent/application/manifest.py`
- Test: `tests/unit/test_manifest.py` (신규), `tests/contract/test_worker_flow.py` (추가)

**Interfaces:**
- `application/manifest.py`: `build_manifest(job, results: list[dict]) -> dict`(job_id/job_type/generated_at/approved_at/request(제목·스타일·instrumental만 — 가사·프롬프트 전문 제외)/results/app_version/locator_catalog_version/warnings), `write_outputs(out_dir, job, downloads) -> dict` — request.json 전문 저장, custom이면 lyrics.txt, manifest.json 저장. `sha256_of(path) -> str`.
- 워커: `_handlers[RESULT_DETECTED] = _to_downloading`(전진만), `_handlers[DOWNLOADING] = _download_results`:
  - 출력 폴더: `settings.output_dir / f"{job.created_at[:10]}_{job.id}"`
  - 각 신규 카드: `page.expect_download()` + `download_link.click()` → `save_as(result-NN<확장자>)` → 크기>0 검증 + SHA-256
  - 항목별 실패는 기록하고 계속. 성공 0건이면 `DownloadError` → FAILED. 일부 실패면 result_json에 `"completed_with_warnings": true`.
  - manifest 저장 후 `transition(COMPLETED)` — 스펙 §5 완료 조건 전 항목 충족 시에만.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_manifest.py`:

```python
import hashlib
import json

from application.manifest import build_manifest, sha256_of, write_outputs
from core.types import JobType
from persistence.models import Job


def _job() -> Job:
    return Job.new(
        JobType.CUSTOM_GENERATE,
        {"title": "여름 저녁", "lyrics": "첫 줄\n둘째 줄", "style": "folk",
         "instrumental": False},
        approval_required=True,
        app_version="0.1.0",
        catalog_version="2026.07.1",
    )


def test_build_manifest_excludes_lyrics():
    job = _job()
    manifest = build_manifest(job, results=[])
    assert manifest["request"] == {
        "title": "여름 저녁", "style": "folk", "instrumental": False,
    }
    assert "lyrics" not in json.dumps(manifest)


def test_write_outputs_creates_files(tmp_path):
    job = _job()
    audio = tmp_path / "dl" / "result-01.mp3"
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"ID3fake-audio")
    downloads = [{
        "suno_id": "new-1", "file": audio.name,
        "size": audio.stat().st_size, "sha256": sha256_of(audio),
    }]
    out_dir = tmp_path / "out"
    manifest = write_outputs(out_dir, job, downloads)
    assert (out_dir / "manifest.json").exists()
    assert (out_dir / "request.json").exists()
    assert (out_dir / "lyrics.txt").read_text(encoding="utf-8") == "첫 줄\n둘째 줄"
    assert manifest["results"][0]["sha256"] == hashlib.sha256(
        b"ID3fake-audio"
    ).hexdigest()
```

`tests/contract/test_worker_flow.py` 끝에 (전체 완주 시나리오):

```python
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
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_manifest.py tests/contract/test_worker_flow.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-6-red.txt"`

- [ ] **Step 3: 최소 구현**

`application/manifest.py`:

```python
"""출력물 작성 (스펙 §8, 2차 요구사항 §16.3~16.4).

Manifest에는 가사·프롬프트 전문을 넣지 않는다. request.json은 로컬 전문
보존용이고, custom Job의 가사는 lyrics.txt로 분리 저장한다.
"""

import hashlib
import json
from pathlib import Path

from core.types import JobType
from persistence.models import Job, utcnow

_REQUEST_SUMMARY_KEYS = ("title", "style", "instrumental")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(job: Job, results: list[dict], warnings: list[str] | None = None) -> dict:
    request = json.loads(job.request_json)
    return {
        "job_id": job.id,
        "job_type": job.type.value,
        "generated_at": utcnow(),
        "approved_at": job.approved_at,
        "request": {
            k: request[k] for k in _REQUEST_SUMMARY_KEYS if k in request
        },
        "results": results,
        "warnings": warnings or [],
        "app_version": job.app_version,
        "locator_catalog_version": job.locator_catalog_version,
    }


def write_outputs(out_dir: Path, job: Job, downloads: list[dict],
                  warnings: list[str] | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    request = json.loads(job.request_json)
    (out_dir / "request.json").write_text(
        json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if job.type == JobType.CUSTOM_GENERATE and request.get("lyrics"):
        (out_dir / "lyrics.txt").write_text(request["lyrics"], encoding="utf-8")
    manifest = build_manifest(job, downloads, warnings)
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
```

`application/worker.py` — import에 `from pathlib import Path`, `from application.manifest import sha256_of, write_outputs`, 예외에 `DownloadError` 추가. `_handlers`에 `JobState.RESULT_DETECTED: self._to_downloading`, `JobState.DOWNLOADING: self._download_results` 추가. 메서드:

```python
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
                    async with page.expect_download() as download_info:
                        await feed.download_link(card_id).click()
                    download = await download_info.value
                    suffix = Path(download.suggested_filename).suffix or ".mp3"
                    target = out_dir / f"result-{index:02d}{suffix}"
                    await download.save_as(target)
                    if target.stat().st_size <= 0:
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
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_manifest.py tests/contract/test_worker_flow.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-6-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p6-task-6-full.txt"`

```powershell
git add suno-browser-agent/application/manifest.py suno-browser-agent/application/worker.py suno-browser-agent/tests/unit/test_manifest.py suno-browser-agent/tests/contract/test_worker_flow.py
git commit -m "feat(sp-a): 결과 다운로드와 Manifest 완주 구현"
```

---

## Plan 6 완료 기준

- [ ] `python -m pytest -q` 전체 통과, `-m contract` 통과 (완주 시나리오 포함)
- [ ] 완료 조건(파일 존재·크기>0·SHA-256·Manifest) 전 항목이 테스트로 고정
- [ ] submit_confirmed가 신규 카드 확인 시점에 설정됨 (기준점 방식)
- [ ] Manifest·Job 응답에 가사·프롬프트 전문 미포함 (request.json·lyrics.txt는 로컬 전문 보존)
- [ ] 커밋 6개, TDD 아티팩트 `.superpowers/sdd/p6-task-*.txt` 존재

## 스펙 커버리지 (Plan 6 기준)

| 스펙 요구 | 커버 |
|---|---|
| §5 기준점 캡처(클릭 전)·신규 카드 차등 탐지·submit_confirmed | Task 4 |
| §5 완료 조건(파일·크기·SHA-256·Manifest), 부분 실패 completed_with_warnings | Task 6 |
| §8 출력 구조·Manifest 스키마(요약 request, 전문은 request.json/lyrics.txt) | Task 6 |
| 감시 폴링·GENERATION_TIMEOUT | Task 5 |
| approve 감사 이벤트(§8 approvals 대체 결정)·FIFO·워커 최후 방어·가드 확장 | Task 1, 2 |
| 나머지 (재시작 복구·알림·doctor 완성·패키징·실 E2E·카탈로그 교정 → Plan 7) | 후속 계획 |
