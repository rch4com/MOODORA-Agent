# SP-A MySuno Browser Agent — Plan 4/7: 브라우저·Job 하드닝 2차 (Hardening II)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Plan 2·3 최종 리뷰가 확정한 선행 태스크 10개를 전부 해소한다 — Playwright 예외 래핑, 세션 서비스 동시성 일원화, simple 모드 실탐지, 활성 페이지 선택, pause/cancel 의미론, resume 목적지 로직, submit 가드 복원, SunoBrowserClient Protocol, 재탐색 가드. Plan 5(생성 워크플로·워커)가 안전하게 쌓일 토대를 완성한다.

**Architecture:** 기존 계층 불변. 새 코드 없이 기존 모듈 강화가 중심이다. 유일한 신규 모듈은 `browser/client.py`(Protocol 정의)뿐.

**Tech Stack:** 기존과 동일. **Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`

## 계획 시리즈 조정 (6개 → 7개)

| 계획 | 범위 |
|---|---|
| Plan 4 (본 문서) | 선행 하드닝 10건 (Plan 2·3 최종 리뷰 확정 목록) |
| Plan 5 | Simple/Custom Generate Workflow, 워커 루프, Job MCP 도구(generate/approve/resume/cancel/get/list), SunoBrowserClient 구현 |
| Plan 6 | 결과 카드 기준점 탐지, 다운로드, SHA-256, Manifest, capability_snapshots 영속화 |
| Plan 7 | 재시작 복구, 토스트 알림, doctor 완성, 패키징(단일 패키지명+resources+scripts, ProfileLock 핸들 잠금), 실제 Suno 수동 E2E·카탈로그 교정 |

## Global Constraints

- Plan 1~3의 Global Constraints 전부 승계 (명령은 `suno-browser-agent/`에서, 커밋 `<type>(<scope>): 한글 제목` 50자 이내, TDD RED→GREEN + 태스크당 커밋, 프로덕션 deps 3개, CAPTCHA 판별만, 실제 Suno 접속 자동 테스트 금지).
- **TDD 증거는 Tee-Object 파일 캡처 필수, 캡처 txt 편집 절대 금지.** 출력이 기대와 다르면 그대로 두고 리포트에 사실대로 설명하라(기대 서술이 틀렸던 전례가 있고, 그 경우에도 실측이 우선이다).
- 상태 전환 의미론 변경(Task 5·6)은 반드시 `application/state_machine.py`·`application/job_service.py` docstring에 결정 근거를 남긴다.
- RUN_BROWSER_IT 게이트 테스트는 이 계획에서 새로 추가하지 않는다(전부 unit/contract).

---

### Task 1: Playwright 원시 예외 래핑 — safe goto

**Files:**
- Modify: `suno-browser-agent/browser/pages/base_page.py`
- Modify: `suno-browser-agent/application/session_service.py`
- Test: `suno-browser-agent/tests/unit/test_base_page_goto.py` (신규)

**Interfaces:**
- Produces: `base_page.goto(page, url)` — `page.goto` 실패(`playwright.async_api.Error`)를 `NavigationError`로 래핑하되 메시지에는 `mask_url(url)`만 담는다(원본 URL·쿼리 비노출). `BrowserSessionService.open_browser`가 이를 사용 → 도구 응답이 Envelope+마스킹 경로를 타게 된다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_base_page_goto.py`:

```python
import pytest
from playwright.async_api import Error as PlaywrightError

from browser.pages.base_page import goto
from core.exceptions import NavigationError


class _BoomPage:
    async def goto(self, url):
        raise PlaywrightError("net::ERR_NAME_NOT_RESOLVED")


class _OkPage:
    def __init__(self):
        self.visited = None

    async def goto(self, url):
        self.visited = url


async def test_goto_wraps_playwright_error_with_masked_url():
    with pytest.raises(NavigationError) as exc_info:
        await goto(_BoomPage(), "https://suno.com/create?code=SECRET")
    message = str(exc_info.value)
    assert "SECRET" not in message
    assert "?***" in message


async def test_goto_passes_through_on_success():
    page = _OkPage()
    await goto(page, "https://suno.com/create")
    assert page.visited == "https://suno.com/create"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_base_page_goto.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-1-red.txt"`
Expected: FAIL — `ImportError: cannot import name 'goto'`

- [ ] **Step 3: 최소 구현**

`browser/pages/base_page.py` — import에 `from playwright.async_api import Error as PlaywrightError`와 `from core.exceptions import NavigationError`(기존 예외 import 라인에 추가) 반영 후 파일 끝에 추가:

```python
async def goto(page: Page, url: str) -> None:
    """page.goto의 Playwright 원시 예외를 NavigationError로 래핑한다.

    메시지에는 마스킹된 URL만 담는다 — Envelope·로그로 나가는 경로에서
    쿼리·자격증명이 노출되지 않도록 하는 경계 지점이다(스펙 §7·§11).
    """
    try:
        await page.goto(url)
    except PlaywrightError as e:
        raise NavigationError(f"페이지 이동 실패: {mask_url(url)}") from e
```

`application/session_service.py` — import에 `from browser.pages.base_page import goto` 추가, `open_browser()`의 `await page.goto(self._create_url)`를 `await goto(page, self._create_url)`로 교체.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_base_page_goto.py tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-1-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-1-full.txt"`

```powershell
git add suno-browser-agent/browser/pages/base_page.py suno-browser-agent/application/session_service.py suno-browser-agent/tests/unit/test_base_page_goto.py
git commit -m "fix(sp-a): 페이지 이동 예외를 마스킹 래핑"
```

---

### Task 2: 세션 서비스 동시성 일원화

**Files:**
- Modify: `suno-browser-agent/application/session_service.py`
- Test: `suno-browser-agent/tests/unit/test_session_service.py` (추가)

**Interfaces:**
- Produces: `status()/open_browser()/detect_capabilities()` 세 공개 메서드 전부가 `_svc_lock` 안에서 실행된다(내부 `_status_unlocked`/`_open_unlocked`로 재진입 없이). 공개 시그니처 불변.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_session_service.py` 끝에 추가:

```python
import asyncio

from browser.locator_catalog import LocatorCatalog


class SlowRuntime:
    def __init__(self):
        self.active = 0
        self.max_active = 0
        self._running = False

    @property
    def running(self):
        return self._running

    def profile_locked_by_other(self):
        return False

    async def start(self):
        self._running = True

    async def page(self):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0.02)
        self.active -= 1
        return None


async def test_service_calls_are_serialized(monkeypatch):
    import application.session_service as ss
    from browser.pages.login_page import SessionProbe

    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    async def fake_detect(page, catalog):
        return {"models": [], "modes": [], "options": {}, "catalog_version": "x"}

    async def fake_goto(page, url):
        return None

    monkeypatch.setattr(ss, "probe", fake_probe)
    monkeypatch.setattr(ss, "detect", fake_detect)
    monkeypatch.setattr(ss, "goto", fake_goto)
    runtime = SlowRuntime()
    service = ss.BrowserSessionService(runtime, LocatorCatalog.default())
    # detect를 먼저 시작해야 구 구현의 "락 밖 page() 접근"이
    # 뒤따르는 open_browser의 락 내 page()와 실제로 겹친다 (RED 성립 조건).
    await asyncio.gather(service.detect_capabilities(), service.open_browser())
    assert runtime.max_active == 1
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-2-red.txt"`
Expected: 신규 테스트 FAIL (max_active 2 — detect가 락 밖에서 page()에 접근)

- [ ] **Step 3: 최소 구현**

`application/session_service.py`의 `BrowserSessionService` 메서드를 다음 구조로 재구성 (본문 로직은 기존 그대로 이동):

```python
    async def status(self) -> SessionStatus:
        async with self._svc_lock:
            return await self._status_unlocked()

    async def open_browser(self) -> SessionStatus:
        async with self._svc_lock:
            return await self._open_unlocked()

    async def detect_capabilities(self) -> dict:
        async with self._svc_lock:
            await self._open_unlocked()
            page = await self._runtime.page()
            return await detect(page, self._catalog)

    async def _status_unlocked(self) -> SessionStatus:
        # (기존 status 본문 그대로)

    async def _open_unlocked(self) -> SessionStatus:
        await self._runtime.start()
        page = await self._runtime.page()
        await goto(page, self._create_url)
        return await self._status_unlocked()
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-2-green.txt"`
Expected: 기존 4개 + 신규 1개 전부 PASS

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-2-full.txt"`

```powershell
git add suno-browser-agent/application/session_service.py suno-browser-agent/tests/unit/test_session_service.py
git commit -m "fix(sp-a): 세션 서비스 호출을 단일 락으로 직렬화"
```

---

### Task 3: simple 모드 화면 증거 기반 판정

**Files:**
- Modify: `suno-browser-agent/browser/capability_detector.py`
- Test: `suno-browser-agent/tests/contract/test_capability_detector.py` (추가)

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/contract/test_capability_detector.py` 끝에 추가:

```python
async def test_detect_reports_no_modes_when_logged_out(browser_page):
    catalog = LocatorCatalog.default()
    await browser_page.goto(fixture_uri("logged_out.html"))
    caps = await detect(browser_page, catalog)
    assert caps["modes"] == []
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_capability_detector.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-3-red.txt"`
Expected: 신규 FAIL (modes == ["simple"] 하드코딩), 기존 2개 PASS

- [ ] **Step 3: 최소 구현**

`browser/capability_detector.py`의 modes 판정을 교체:

```python
    modes = []
    if await exists(page, catalog, "create", "prompt_input"):
        modes.append("simple")
    if await exists(page, catalog, "create", "custom_mode_toggle"):
        modes.append("custom")
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_capability_detector.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-3-green.txt"`
Expected: 3 passed (기존 create_logged_in 열화 테스트는 prompt_input이 있어 ["simple"] 유지)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-3-full.txt"`

```powershell
git add suno-browser-agent/browser/capability_detector.py suno-browser-agent/tests/contract/test_capability_detector.py
git commit -m "fix(sp-a): simple 모드를 화면 증거로 판정"
```

---

### Task 4: 활성 페이지 선택 전략

**Files:**
- Modify: `suno-browser-agent/browser/runtime.py`
- Test: `suno-browser-agent/tests/unit/test_runtime.py` (추가)

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_runtime.py` 끝에 추가:

```python
class _FakeOpenPage:
    def __init__(self, closed=False):
        self._closed = closed

    def is_closed(self):
        return self._closed


async def test_page_prefers_most_recent_open_page(tmp_path):
    runtime = BrowserRuntime(_settings(tmp_path))
    first, second, closed = _FakeOpenPage(), _FakeOpenPage(), _FakeOpenPage(closed=True)

    class _Ctx:
        pages = [first, second, closed]

    runtime._context = _Ctx()
    assert await runtime.page() is second
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-4-red.txt"`
Expected: 신규 FAIL (현 구현은 pages[0]=first 반환)

- [ ] **Step 3: 최소 구현**

`browser/runtime.py`의 `page()`를 교체:

```python
    async def page(self) -> Page:
        """가장 최근에 열린(닫히지 않은) 페이지를 반환한다.

        OAuth 로그인 팝업 등 새 페이지가 뜨는 경우 최신 페이지가 사용자
        상호작용의 실제 대상이다. 팝업이 닫히면 다시 원래 페이지로 돌아간다.
        """
        context = await self.start()
        open_pages = [p for p in context.pages if not p.is_closed()]
        if open_pages:
            return open_pages[-1]
        return await context.new_page()
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-4-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-4-full.txt"`

```powershell
git add suno-browser-agent/browser/runtime.py suno-browser-agent/tests/unit/test_runtime.py
git commit -m "fix(sp-a): 활성 페이지를 최신 페이지로 선택"
```

---

### Task 5: pause/cancel 의미론 확정 — 블랭킷 규칙 조이기

**Files:**
- Modify: `suno-browser-agent/application/state_machine.py`
- Test: `suno-browser-agent/tests/unit/test_state_machine.py` (추가)

**결정 사항 (docstring에 기록할 것):**
- 자기 전환 금지. CANCELLED는 모든 비터미널에서 허용.
- PAUSED는 활성 상태에서만(DRAFT·PAUSED 제외) — DRAFT는 시작 전이라 일시정지가 무의미.
- FAILED도 DRAFT·PAUSED에서는 불허 — PAUSED Job은 재개(QUEUED) 후에만 실패할 수 있다.
- PAUSED의 출구는 QUEUED(재개)·CANCELLED뿐.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_state_machine.py` 끝에 추가:

```python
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
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_state_machine.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-5-red.txt"`
Expected: 신규 3개 FAIL (현 블랭킷 규칙이 DRAFT→PAUSED, PAUSED→FAILED, PAUSED→PAUSED 허용), 기존 6개 PASS

- [ ] **Step 3: 최소 구현**

`application/state_machine.py`의 `can_transition`을 교체 (모듈 docstring에 위 결정 사항 4줄 추가):

```python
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
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_state_machine.py tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-5-green.txt"`
Expected: 전부 PASS (기존 test_any_active_state_can_pause_cancel_fail의 세 단언은 활성 상태 대상이라 유지)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-5-full.txt"`

```powershell
git add suno-browser-agent/application/state_machine.py suno-browser-agent/tests/unit/test_state_machine.py
git commit -m "fix(sp-a): pause와 cancel 전환 의미론 확정"
```

---

### Task 6: resume 목적지 저장·복귀 로직

**Files:**
- Modify: `suno-browser-agent/persistence/models.py` (Job에 `resume_state: str | None = None` 필드를 **맨 끝에** 추가)
- Modify: `suno-browser-agent/persistence/database.py` (SCHEMA에 `resume_state TEXT` 컬럼 + 레거시 DB 마이그레이션)
- Modify: `suno-browser-agent/application/job_service.py`
- Test: `suno-browser-agent/tests/unit/test_job_service.py`, `tests/unit/test_repositories.py` (추가)

**Interfaces:**
- Produces: USER_ACTION_REQUIRED 진입 시 `job.resume_state = 직전 상태값` 저장. UAR → RESUMABLE 이탈 시 목적지가 `resume_state`와 다르면 `InvalidStateTransitionError`, 일치하면 전환 후 `resume_state=None`. UAR → PAUSED/CANCELLED/FAILED는 무관하게 허용. `connect()`가 레거시 DB에 `resume_state` 컬럼을 자동 추가.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_repositories.py` 끝에 추가:

```python
import sqlite3 as _sqlite3


def test_connect_adds_resume_state_to_legacy_db(tmp_path):
    db_path = tmp_path / "db" / "agent.sqlite3"
    db_path.parent.mkdir(parents=True)
    legacy = _sqlite3.connect(db_path)
    legacy.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY)")
    legacy.commit()
    legacy.close()
    conn = connect(db_path)
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    assert "resume_state" in cols
    conn.close()
```

`tests/unit/test_job_service.py` 끝에 추가:

```python
from application.state_machine import RESUMABLE_STATES

_PIPELINE_PATH = [
    JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
    JobState.FILLING_FORM, JobState.AWAITING_APPROVAL, JobState.SUBMITTING,
    JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
    JobState.DOWNLOADING,
]


def _walk_to(service, job, target):
    for state in _PIPELINE_PATH:
        service.transition(job, state)
        if state == target:
            return


@pytest.mark.parametrize(
    "origin", sorted(RESUMABLE_STATES, key=lambda s: s.value)
)
def test_resume_returns_only_to_interruption_point(service, origin):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    _walk_to(service, job, origin)
    service.transition(job, JobState.USER_ACTION_REQUIRED, reason="captcha")
    assert service.repo.get(job.id).resume_state == origin.value
    wrong = next(
        s for s in sorted(RESUMABLE_STATES, key=lambda s: s.value) if s != origin
    )
    with pytest.raises(InvalidStateTransitionError):
        service.transition(job, wrong)
    service.transition(job, origin)
    loaded = service.repo.get(job.id)
    assert loaded.state == origin
    assert loaded.resume_state is None
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-6-red.txt"`
Expected: 신규 테스트들 FAIL (`resume_state` 부재)

- [ ] **Step 3: 최소 구현**

`persistence/models.py`: `Job` dataclass 필드 목록 **맨 끝**(`locator_catalog_version` 뒤)에 추가:

```python
    resume_state: str | None = None
```

`persistence/database.py`: SCHEMA의 jobs 컬럼 목록 끝(`locator_catalog_version` 줄 뒤)에 `,` 연결로 추가:

```sql
  resume_state TEXT
```

그리고 `connect()`의 `executescript` 뒤에 마이그레이션 호출 추가:

```python
def _ensure_columns(conn: sqlite3.Connection) -> None:
    """레거시 DB에 이후 계획에서 추가된 컬럼을 보강한다 (append-only 마이그레이션)."""
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    if "resume_state" not in existing:
        conn.execute("ALTER TABLE jobs ADD COLUMN resume_state TEXT")
        conn.commit()
```

`application/job_service.py` — import에 `from application.state_machine import ensure_transition, RESUMABLE_STATES`로 확장. `transition()`에서 `ensure_transition` 직후·스냅샷 이전에 검증 추가:

```python
        if (
            job.state == JobState.USER_ACTION_REQUIRED
            and new_state in RESUMABLE_STATES
            and job.resume_state is not None
            and new_state.value != job.resume_state
        ):
            raise InvalidStateTransitionError(
                f"{job.id}: 재개 목적지는 {job.resume_state}이어야 함"
                f" (요청: {new_state.value})"
            )
```

그리고 뮤테이션 블록에 추가 (requires_user_action 갱신 근처):

```python
        if new_state == JobState.USER_ACTION_REQUIRED:
            job.resume_state = old_state.value
        elif (
            old_state == JobState.USER_ACTION_REQUIRED
            and new_state in RESUMABLE_STATES
        ):
            job.resume_state = None
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-6-green.txt"`
Expected: 전부 PASS (파라미터라이즈 8건 포함)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-6-full.txt"`

```powershell
git add suno-browser-agent/persistence/models.py suno-browser-agent/persistence/database.py suno-browser-agent/application/job_service.py suno-browser-agent/tests/unit/test_job_service.py suno-browser-agent/tests/unit/test_repositories.py
git commit -m "feat(sp-a): 재개 목적지 저장과 복귀 검증 추가"
```

---

### Task 7: submit 가드 저장 실패 복원과 오류 필드 분기 테스트

**Files:**
- Modify: `suno-browser-agent/application/job_service.py`
- Test: `suno-browser-agent/tests/unit/test_job_service.py` (추가)

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_job_service.py` 끝에 추가:

```python
def test_submit_mark_restores_on_persistence_failure(tmp_path):
    from persistence.database import connect
    from persistence.repositories import JobRepository

    conn = connect(tmp_path / "submit.sqlite3")
    svc = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    conn.close()
    from core.exceptions import PersistenceError

    with pytest.raises(PersistenceError):
        svc.mark_submit_attempted(job)
    assert job.submit_attempted_at is None


def test_error_fields_preserved_on_failed_exit(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job, JobState.USER_ACTION_REQUIRED,
        reason="captcha", error=CaptchaRequiredError("verify"),
    )
    service.transition(job, JobState.FAILED)
    loaded = service.repo.get(job.id)
    assert loaded.error_code == "CAPTCHA_REQUIRED"


def test_error_fields_replaced_by_new_error_on_exit(service):
    from core.exceptions import NavigationError

    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job, JobState.USER_ACTION_REQUIRED,
        reason="captcha", error=CaptchaRequiredError("verify"),
    )
    service.transition(job, JobState.CHECKING_LOGIN, error=NavigationError("nav"))
    loaded = service.repo.get(job.id)
    assert loaded.error_code == "NAVIGATION"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-7-red.txt"`
Expected: `test_submit_mark_restores_on_persistence_failure` FAIL (복원 없음). 나머지 두 테스트는 현 구현에서도 통과할 수 있다 — 그대로 두라(회귀 고정 목적).

- [ ] **Step 3: 최소 구현**

`application/job_service.py`에 private 헬퍼를 추가하고 세 쓰기 메서드가 공유:

```python
    def _persist_restoring(
        self,
        job: Job,
        snapshot: Job,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None = None,
    ) -> None:
        try:
            self.repo.save_with_event(job, event_type, old_state, new_state, payload)
        except PersistenceError:
            for f in dataclasses.fields(job):
                setattr(job, f.name, getattr(snapshot, f.name))
            raise
```

`transition()`의 try/except 블록을 `self._persist_restoring(job, snapshot, "state_changed", old_state, new_state, {"reason": reason} if reason else None)` 한 줄로 교체. `mark_submit_attempted`/`confirm_submit`도 스냅샷 후 `_persist_restoring` 사용:

```python
    def mark_submit_attempted(self, job: Job) -> Job:
        snapshot = dataclasses.replace(job)
        job.submit_attempted_at = utcnow()
        self._persist_restoring(job, snapshot, "submit_attempted", job.state, job.state)
        return job

    def confirm_submit(self, job: Job) -> Job:
        snapshot = dataclasses.replace(job)
        job.submit_confirmed = True
        self._persist_restoring(job, snapshot, "submit_confirmed", job.state, job.state)
        return job
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-7-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-7-full.txt"`

```powershell
git add suno-browser-agent/application/job_service.py suno-browser-agent/tests/unit/test_job_service.py
git commit -m "fix(sp-a): 제출 표시 저장 실패 시 인메모리 복원"
```

---

### Task 8: SunoBrowserClient Protocol과 재탐색 가드

**Files:**
- Create: `suno-browser-agent/browser/client.py`
- Modify: `suno-browser-agent/application/session_service.py`
- Modify: `suno-browser-agent/core/server.py`
- Test: `suno-browser-agent/tests/unit/test_client_protocol.py` (신규), `tests/unit/test_session_service.py` (추가)

**Interfaces:**
- Produces:
  - `SunoBrowserClient` Protocol(runtime_checkable, 스펙 §4.2 부분집합): `ensure_session/generate_music/generate_custom_music/get_job/resume_job/cancel_job` — Plan 5의 Workflow Facade가 구현
  - `BrowserSessionService(..., repo: JobRepository | None = None)` — `_open_unlocked()`가 BUSY 상태 Job(FILLING_FORM~DOWNLOADING) 존재 시 `goto`를 생략(현재 화면 보존)
  - `build_server`가 DB repo를 조립해 주입

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_client_protocol.py`:

```python
from browser.client import SunoBrowserClient


class _StubClient:
    async def ensure_session(self): ...
    async def generate_music(self, request): ...
    async def generate_custom_music(self, request): ...
    async def get_job(self, job_id): ...
    async def resume_job(self, job_id): ...
    async def cancel_job(self, job_id): ...


def test_stub_satisfies_client_protocol():
    assert isinstance(_StubClient(), SunoBrowserClient)


def test_incomplete_stub_fails_protocol():
    class Missing:
        async def ensure_session(self): ...

    assert not isinstance(Missing(), SunoBrowserClient)
```

`tests/unit/test_session_service.py` 끝에 추가:

```python
def _busy_repo(tmp_path):
    from application.job_service import JobService
    from core.types import JobState, JobType
    from persistence.database import connect
    from persistence.repositories import JobRepository

    repo = JobRepository(connect(tmp_path / "busy.sqlite3"))
    svc = JobService(repo, app_version="0.1.0", catalog_version="2026.07.1")
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    for state in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN,
        JobState.NAVIGATING, JobState.FILLING_FORM,
    ):
        svc.transition(job, state)
    return repo


async def _open_with(monkeypatch, runtime, repo):
    import application.session_service as ss
    from browser.pages.login_page import SessionProbe

    calls = {"goto": 0}

    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    async def fake_goto(page, url):
        calls["goto"] += 1

    monkeypatch.setattr(ss, "probe", fake_probe)
    monkeypatch.setattr(ss, "goto", fake_goto)
    service = ss.BrowserSessionService(
        runtime, LocatorCatalog.default(), repo=repo
    )
    await service.open_browser()
    return calls


async def test_open_browser_skips_goto_when_job_busy(monkeypatch, tmp_path):
    calls = await _open_with(monkeypatch, SlowRuntime(), _busy_repo(tmp_path))
    assert calls["goto"] == 0


async def test_open_browser_navigates_when_idle(monkeypatch, tmp_path):
    calls = await _open_with(monkeypatch, SlowRuntime(), None)
    assert calls["goto"] == 1
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_client_protocol.py tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-8-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.client'`, `TypeError: ... unexpected keyword argument 'repo'`

- [ ] **Step 3: 최소 구현**

`browser/client.py`:

```python
"""SunoBrowserClient Protocol (스펙 §4.2).

Browser Workflow Facade의 공개 계약. 구현체는 Plan 5의 Workflow 조립에서
제공되며, 도구 계층은 이 Protocol만 알면 된다. 반환 dict의 구체 스키마는
Plan 5에서 DTO로 승격한다.
"""

from typing import Protocol, runtime_checkable

from application.session_service import SessionStatus


@runtime_checkable
class SunoBrowserClient(Protocol):
    async def ensure_session(self) -> SessionStatus: ...

    async def generate_music(self, request: dict) -> dict: ...

    async def generate_custom_music(self, request: dict) -> dict: ...

    async def get_job(self, job_id: str) -> dict: ...

    async def resume_job(self, job_id: str) -> dict: ...

    async def cancel_job(self, job_id: str) -> dict: ...
```

`application/session_service.py`:
- import 추가: `from core.types import JobState`, `from persistence.repositories import JobRepository`
- 클래스 상수·시그니처·가드 추가:

```python
    BUSY_STATES = (
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING,
    )

    def __init__(
        self,
        runtime: BrowserRuntime,
        catalog: LocatorCatalog,
        create_url: str = SUNO_CREATE_URL,
        repo: JobRepository | None = None,
    ):
        ...
        self._repo = repo

    def _browser_busy(self) -> bool:
        if self._repo is None:
            return False
        return any(
            self._repo.list_jobs(state=state, limit=1)
            for state in self.BUSY_STATES
        )
```

`_open_unlocked()`의 goto 줄을 다음으로 교체:

```python
        if not self._browser_busy():
            await goto(page, self._create_url)
```

`core/server.py`: import에 `from persistence.database import connect`, `from persistence.repositories import JobRepository` 추가, 기본 조립을 다음으로 교체:

```python
    if sessions is None:
        runtime = BrowserRuntime(settings)
        repo = JobRepository(connect(settings.db_path))
        sessions = BrowserSessionService(
            runtime, LocatorCatalog.default(), repo=repo
        )
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_client_protocol.py tests/unit/test_session_service.py tests/unit/test_server.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-8-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p4-task-8-full.txt"`

```powershell
git add suno-browser-agent/browser/client.py suno-browser-agent/application/session_service.py suno-browser-agent/core/server.py suno-browser-agent/tests/unit/test_client_protocol.py suno-browser-agent/tests/unit/test_session_service.py
git commit -m "feat(sp-a): 클라이언트 계약과 재탐색 가드 추가"
```

---

## Plan 4 완료 기준

- [ ] `python -m pytest -q` 전체 통과 (browser 마커만 skipped)
- [ ] 선행 태스크 10개 전부 해소 (원장 목록 대비 1:1 확인)
- [ ] resume 파라미터라이즈 8종 통과, 레거시 DB 마이그레이션 테스트 통과
- [ ] 커밋 8개(태스크당 1개), TDD 아티팩트 `.superpowers/sdd/p4-task-*.txt` 존재

## 스펙 커버리지 (Plan 4 기준)

| 원장 선행 태스크 | 커버 |
|---|---|
| #10 Playwright 예외 래핑 | Task 1 |
| #8 세션 서비스 동시성 일원화 | Task 2 |
| #9 simple 모드 화면 증거 판정 | Task 3 |
| #2 probe 페이지 선택 전략 | Task 4 |
| #3 pause/cancel 의미론 | Task 5 |
| #4 resume 목적지 + 8종 파라미터라이즈 | Task 6 |
| #6 submit 가드 복원, #7 오류 필드 분기 테스트 | Task 7 |
| #5 Client Protocol, #1 재탐색 가드(확장 범위 포함 — detect_capabilities도 _open_unlocked 경유로 동일 가드) | Task 8 |
| 나머지 (워크플로·워커·도구 → Plan 5) | 후속 계획 |
