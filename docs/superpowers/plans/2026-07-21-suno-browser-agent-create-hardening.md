# SP-A MySuno Browser Agent — Plan 3/6: 하드닝과 Create 화면 (Hardening & Create Page)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Plan 1·2 최종 리뷰의 이관 항목(트랜잭션 원자성, 마스킹 보강, ambiguous 정책, 동시성 가드)을 해소하고, Create 화면 Page Object(입력·검증·토글·1회 클릭)와 Capability 탐지(`suno_list_capabilities`)를 TDD로 구축한다.

**Architecture:** 기존 계층 유지. CreatePage는 화면 조작·검증만 담당하고(상태 전환 없음 — Workflow는 Plan 4), 입력 후 실제 값을 재독해 잘림·유니코드 손상을 거부한다(2차 요구사항 §14.3). Capability는 화면 실탐지 결과만 반환한다(고정 Enum 신뢰 금지 — 스펙 §7).

**Tech Stack:** Plan 2와 동일 (Python 3.12+, mcp, pydantic, playwright)

**Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`
**선행 계획:** Plan 1(기반), Plan 2(브라우저 기반) — 모두 main 병합됨

## 계획 시리즈 조정 (5개 → 6개)

| 계획 | 범위 |
|---|---|
| Plan 3 (본 문서) | 이관 하드닝 4건 + CreatePage + Capability 탐지 |
| Plan 4 | Simple/Custom Generate Workflow, 승인·재개·취소 Job 도구, 워커 루프, pause/cancel 의미론, resume 목적지 로직, suno_open_browser 재탐색 가드, probe 페이지 선택 전략 |
| Plan 5 | 결과 카드 기준점 탐지, 다운로드, SHA-256, Manifest |
| Plan 6 | 재시작 복구, 토스트 알림, doctor 완성, 패키징(단일 패키지명+resources+scripts, ProfileLock 열린 핸들 잠금 강화), 실제 Suno 수동 E2E·카탈로그 교정 |

## Global Constraints

- Plan 1·2의 Global Constraints 전부 승계 (명령은 `suno-browser-agent/`에서, 커밋 `<type>(<scope>): 한글 제목` 50자 이내, TDD RED→GREEN + 태스크당 커밋, 프로덕션 deps 3개, CAPTCHA 판별만, 실제 Suno 접속 자동 테스트 금지, Fixture 자체 최소 구조).
- **TDD 증거는 Tee-Object 파일 캡처 필수, 캡처된 txt 파일 편집 절대 금지** (세션 중 2회 적발 — 리뷰어 재현 대조 상시 작동).
- Create 클릭은 Page Object 수준에서 "1회 클릭 메서드"만 제공한다 — 중복 방지 정책 결정은 JobService(`ensure_can_submit`) 몫이며 Page Object가 결정하지 않는다.
- 입력 후 반드시 실제 값을 재독해 요청값과 비교한다. 잘렸으면 `InputValidationError` — Create를 실행할 상황을 만들지 않는다.

---

### Task 1: 상태 저장·이벤트 기록 단일 트랜잭션화 (Plan 1 이관)

**Files:**
- Modify: `suno-browser-agent/persistence/repositories.py`
- Modify: `suno-browser-agent/application/job_service.py`
- Test: `suno-browser-agent/tests/unit/test_job_service.py` (추가), `tests/unit/test_repositories.py` (추가)

**Interfaces:**
- Consumes: 기존 `JobRepository`, `JobService`, `Job`, `utcnow`
- Produces: `JobRepository.create_with_event(job)`, `save_with_event(job, event_type, old_state, new_state, payload=None)` — UPDATE/INSERT + 이벤트 INSERT를 **한 트랜잭션**으로. `JobService`의 모든 쓰기(create_job/transition/mark_submit_attempted/confirm_submit)가 이를 사용. `transition()`은 저장 실패 시 인메모리 Job을 스냅샷으로 복원 후 재발생. 기존 `create/save/append_event`는 유지(하위 호환).

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_repositories.py` 끝에 추가:

```python
def test_save_with_event_is_atomic_on_failure(tmp_path):
    conn = connect(tmp_path / "agent.sqlite3")
    repo = JobRepository(conn)
    job = make_job()
    repo.create_with_event(job)
    assert [e["event_type"] for e in repo.events(job.id)] == ["created"]
    conn.close()
    from core.exceptions import PersistenceError
    from core.types import JobState
    with pytest.raises(PersistenceError):
        repo.save_with_event(job, "state_changed", JobState.DRAFT, JobState.QUEUED)
```

`tests/unit/test_job_service.py` 끝에 추가:

```python
def test_transition_failure_restores_memory_state(tmp_path):
    from persistence.database import connect
    from persistence.repositories import JobRepository

    conn = connect(tmp_path / "atomic.sqlite3")
    svc = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    job = svc.create_job(JobType.GENERATE, {"prompt": "x"})
    conn.close()
    from core.exceptions import PersistenceError

    with pytest.raises(PersistenceError):
        svc.transition(job, JobState.STARTING_BROWSER)
    assert job.state == JobState.QUEUED
    assert job.started_at is None


def test_every_state_change_has_matching_event(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    events = service.repo.events(job.id)
    changes = [e for e in events if e["event_type"] == "state_changed"]
    assert [e["new_state"] for e in changes] == [
        "queued", "starting_browser", "checking_login",
    ]
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-1-red.txt"`
Expected: 신규 테스트 FAIL — `AttributeError: 'JobRepository' object has no attribute 'create_with_event'` 계열. (test_every_state_change_has_matching_event는 현 구현에서도 통과할 수 있다 — 그대로 두라.)

- [ ] **Step 3: 최소 구현**

`persistence/repositories.py` — `append_event`의 본문을 헬퍼로 추출하고 두 메서드 추가:

```python
    def create_with_event(self, job: Job) -> None:
        cols = ", ".join(_JOB_COLUMNS)
        marks = ", ".join("?" for _ in _JOB_COLUMNS)
        try:
            with self._conn:
                self._conn.execute(
                    f"INSERT INTO jobs ({cols}) VALUES ({marks})",
                    self._to_row(job),
                )
                self._insert_event(job.id, "created", None, job.state, None)
        except sqlite3.Error as e:
            raise PersistenceError(f"job create 실패: {e}") from e

    def save_with_event(
        self,
        job: Job,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None = None,
    ) -> None:
        job.updated_at = utcnow()
        assigns = ", ".join(f"{c} = ?" for c in _JOB_COLUMNS if c != "id")
        values = [v for c, v in zip(_JOB_COLUMNS, self._to_row(job)) if c != "id"]
        try:
            with self._conn:
                self._conn.execute(
                    f"UPDATE jobs SET {assigns} WHERE id = ?", (*values, job.id)
                )
                self._insert_event(job.id, event_type, old_state, new_state, payload)
        except sqlite3.Error as e:
            raise PersistenceError(f"job save 실패: {e}") from e

    def _insert_event(
        self,
        job_id: str,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None,
    ) -> None:
        # 호출자는 트랜잭션(with self._conn) 안에서 부른다.
        # MAX+1 sequence는 단일 프로세스·단일 커넥션 전제(스펙 §4.1)에서 안전하다.
        (seq,) = self._conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM job_events "
            "WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        self._conn.execute(
            "INSERT INTO job_events "
            "(job_id, sequence, occurred_at, event_type, old_state, "
            " new_state, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                job_id,
                seq,
                utcnow(),
                event_type,
                old_state.value if old_state else None,
                new_state.value if new_state else None,
                json.dumps(payload, ensure_ascii=False) if payload else None,
            ),
        )
```

기존 `append_event`는 본문을 `with self._conn:` + `self._insert_event(...)` 호출로 교체(동작 동일, 중복 제거).

`application/job_service.py` — import에 `import dataclasses` 추가, 쓰기 4곳 교체:

```python
    def create_job(self, job_type, request, approval_required=True) -> Job:
        job = Job.new(
            job_type,
            request,
            approval_required=approval_required,
            app_version=self._app_version,
            catalog_version=self._catalog_version,
        )
        self.repo.create_with_event(job)
        return self.transition(job, JobState.QUEUED)
```

`transition()`: `ensure_transition` 직후에 `snapshot = dataclasses.replace(job)` 추가, 끝의 `repo.save(...)` + `repo.append_event(...)` 두 줄을 다음으로 교체:

```python
        try:
            self.repo.save_with_event(
                job, "state_changed", old_state, new_state,
                {"reason": reason} if reason else None,
            )
        except PersistenceError:
            for f in dataclasses.fields(job):
                setattr(job, f.name, getattr(snapshot, f.name))
            raise
        return job
```

(`PersistenceError`를 import에 추가.) `mark_submit_attempted`/`confirm_submit`의 `save`+`append_event` 두 줄도 각각 `self.repo.save_with_event(job, "submit_attempted", job.state, job.state)` / `self.repo.save_with_event(job, "submit_confirmed", job.state, job.state)` 한 줄로 교체.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_job_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-1-green.txt"`
Expected: 전부 PASS (기존 테스트 포함 — create_job 이벤트 순서 ["created","state_changed"] 유지)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-1-full.txt"`

```powershell
git add suno-browser-agent/persistence/repositories.py suno-browser-agent/application/job_service.py suno-browser-agent/tests/unit/test_repositories.py suno-browser-agent/tests/unit/test_job_service.py
git commit -m "fix(sp-a): 상태 저장과 이벤트 기록을 단일 트랜잭션화"
```

---

### Task 2: 마스킹 보강 — api_key와 URL userinfo (Plan 2 이관)

**Files:**
- Modify: `suno-browser-agent/core/security.py`
- Test: `suno-browser-agent/tests/unit/test_security.py` (추가)

**Interfaces:**
- Consumes/Produces: 기존 `mask_text`/`mask_url` 시그니처 불변. `api_key`/`api-key`/`apikey` 값 마스킹, URL의 `user:pass@` userinfo 제거.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_security.py` 끝에 추가:

```python
def test_mask_text_hides_api_key_variants():
    assert mask_text("api_key=SECRET1 x") == "api_key=*** x"
    assert mask_text("Api-Key: SECRET2") == "Api-Key: ***"
    assert mask_text("apikey=SECRET3") == "apikey=***"


def test_mask_url_strips_userinfo():
    assert (
        mask_url("https://user:hunter2@suno.com/create?a=1")
        == "https://suno.com/create?***"
    )
    assert mask_url("https://user@suno.com/create") == "https://suno.com/create"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_security.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-2-red.txt"`
Expected: 신규 2개 FAIL, 기존 5개 PASS

- [ ] **Step 3: 최소 구현**

`core/security.py` — `_TOKENISH`의 키워드 그룹을 다음으로 교체:

```python
_TOKENISH = re.compile(
    r"(?i)\b(api[_-]?key|token|bearer|cookie|session\w*|key|secret|password)\b"
    r"(\s*[=:]\s*)[^\s;]+"
)
```

`mask_url`을 다음으로 교체:

```python
def mask_url(url: str) -> str:
    parts = urlsplit(url)
    netloc = parts.netloc.rsplit("@", 1)[-1]
    query = "***" if parts.query else ""
    return urlunsplit((parts.scheme, netloc, parts.path, query, ""))
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_security.py tests/unit/test_result.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-2-green.txt"`
Expected: 전부 PASS

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-2-full.txt"`

```powershell
git add suno-browser-agent/core/security.py suno-browser-agent/tests/unit/test_security.py
git commit -m "fix(sp-a): api_key와 URL userinfo 마스킹 보강"
```

---

### Task 3: 존재 판별의 ambiguous 정책 — 다중 매치는 존재 (Plan 2 이관)

**Files:**
- Modify: `suno-browser-agent/browser/pages/base_page.py`
- Create: `suno-browser-agent/tests/fixtures/logged_out_two_signin.html`
- Test: `suno-browser-agent/tests/contract/test_login_page.py` (추가)

**Interfaces:**
- Consumes/Produces: `exists()`가 `LocatorAmbiguousError`를 True(존재)로 흡수한다. `find()`의 Ambiguous 의미론(클릭 대상 선택용 fail-loud)은 불변. probe가 "Sign in 버튼 2개" 페이지에서 오류 대신 ("no","login")을 반환하게 된다.

- [ ] **Step 1: Fixture와 실패하는 테스트 추가**

`tests/fixtures/logged_out_two_signin.html`:

```html
<!DOCTYPE html>
<html><body>
  <header><button>Sign in</button></header>
  <main><button>Sign in</button></main>
</body></html>
```

`tests/contract/test_login_page.py` 끝에 추가:

```python
async def test_logged_out_with_duplicate_signin_buttons(browser_page, catalog):
    await browser_page.goto(fixture_uri("logged_out_two_signin.html"))
    assert await probe(browser_page, catalog) == SessionProbe("no", "login")
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_login_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-3-red.txt"`
Expected: 신규 1개 FAIL — `LocatorAmbiguousError: login.login_marker: 2 matches`, 기존 5개 PASS

- [ ] **Step 3: 최소 구현**

`browser/pages/base_page.py`의 `exists()`를 다음으로 교체:

```python
async def exists(
    page: Page, catalog: LocatorCatalog, page_name: str, element: str
) -> bool:
    """존재 판별. 다중 매치는 '존재함'이다 — Ambiguous 규칙(스펙 §7)은
    클릭 대상 선택(find)의 안전장치이며 존재 판별에는 적용하지 않는다."""
    try:
        await find(page, catalog, page_name, element)
    except LocatorNotFoundError:
        return False
    except LocatorAmbiguousError:
        return True
    return True
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/ -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-3-green.txt"`
Expected: 전부 PASS (test_base_page의 기존 exists 테스트 포함)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-3-full.txt"`

```powershell
git add suno-browser-agent/browser/pages/base_page.py suno-browser-agent/tests/fixtures/logged_out_two_signin.html suno-browser-agent/tests/contract/test_login_page.py
git commit -m "fix(sp-a): 존재 판별에서 다중 매치를 존재로 처리"
```

---

### Task 4: 런타임 동시성 가드와 타입 힌트 (Plan 2 이관)

**Files:**
- Modify: `suno-browser-agent/browser/runtime.py`
- Modify: `suno-browser-agent/application/session_service.py`
- Test: `suno-browser-agent/tests/unit/test_runtime.py` (추가)

**Interfaces:**
- Produces: `BrowserRuntime.start()/stop()`이 `asyncio.Lock`으로 직렬화(동시 start 2회 → launch 1회). `BrowserSessionService.__init__(runtime: BrowserRuntime, ...)` 타입 힌트, `open_browser()`도 서비스 레벨 Lock으로 직렬화. Plan 4의 워커 루프가 이 가드를 전제한다.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_runtime.py` 끝에 추가:

```python
import asyncio


class _FakeContext:
    pages = []

    async def close(self):
        pass


class _FakeChromium:
    def __init__(self, counter):
        self._counter = counter

    async def launch_persistent_context(self, *args, **kwargs):
        self._counter["launches"] += 1
        await asyncio.sleep(0.05)
        return _FakeContext()


class _FakePw:
    def __init__(self, counter):
        self.chromium = _FakeChromium(counter)

    async def stop(self):
        pass


class _FakePwFactory:
    def __init__(self, counter):
        self._counter = counter

    async def start(self):
        return _FakePw(self._counter)


async def test_concurrent_start_launches_once(tmp_path, monkeypatch):
    counter = {"launches": 0}
    monkeypatch.setattr(
        runtime_module, "async_playwright", lambda: _FakePwFactory(counter)
    )
    runtime = BrowserRuntime(_settings(tmp_path))
    await asyncio.gather(runtime.start(), runtime.start())
    assert counter["launches"] == 1
    await runtime.stop()
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-4-red.txt"`
Expected: 신규 테스트 FAIL — launches == 2 (현 구현은 동시 진입 시 이중 기동)

- [ ] **Step 3: 최소 구현**

`browser/runtime.py`: `import asyncio` 추가, `__init__`에 `self._op_lock = asyncio.Lock()` 추가. 기존 `start`를 `_start_locked`로 개명하고 래퍼 추가, `stop`도 동일 패턴:

```python
    async def start(self) -> BrowserContext:
        async with self._op_lock:
            return await self._start_locked()

    async def stop(self) -> None:
        async with self._op_lock:
            await self._stop_locked()
```

(기존 stop 본문은 `_stop_locked`로 개명. `page()`는 `start()`를 호출하므로 그대로 둔다 — 락 재진입 없음.)

`application/session_service.py`: `import asyncio`, `from browser.runtime import BrowserRuntime` 추가. `BrowserSessionService.__init__` 시그니처를 `def __init__(self, runtime: BrowserRuntime, catalog: LocatorCatalog, create_url: str = SUNO_CREATE_URL):`로 교체하고 `self._svc_lock = asyncio.Lock()` 추가. `open_browser()` 본문을 `async with self._svc_lock:`으로 감싼다.

주의: `tests/unit/test_session_service.py`의 `FakeRuntime`은 `BrowserRuntime` 서브클래스가 아니지만 duck-typing으로 동작한다 — Python 타입 힌트는 런타임 강제가 아니므로 기존 테스트는 수정 없이 통과해야 한다.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-4-green.txt"`
Expected: 전부 PASS

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-4-full.txt"`

```powershell
git add suno-browser-agent/browser/runtime.py suno-browser-agent/application/session_service.py suno-browser-agent/tests/unit/test_runtime.py
git commit -m "fix(sp-a): 런타임 시작·종료에 동시성 가드 추가"
```

---

### Task 5: CreatePage — 입력·검증·토글·1회 클릭

**Files:**
- Create: `suno-browser-agent/browser/pages/create_page.py`
- Create: `suno-browser-agent/tests/fixtures/create_form.html`
- Test: `suno-browser-agent/tests/contract/test_create_page.py`

**Interfaces:**
- Consumes: `base_page.find/exists`, `LocatorCatalog`(기존 create 페이지 요소 7종), `InputValidationError`
- Produces: `CreatePage(page, catalog)`: `async is_current() -> bool`, `async fill_prompt(prompt)`, `async enable_custom_mode()`, `async set_instrumental(enabled: bool)`, `async fill_custom_fields(title, lyrics, style)`, `async click_create_once()`. 모든 fill은 재독 검증(불일치 시 `InputValidationError`). Plan 4의 Generate Workflow가 이 메서드만 사용한다.

- [ ] **Step 1: Fixture와 실패하는 테스트 작성**

`tests/fixtures/create_form.html`:

```html
<!DOCTYPE html>
<html><body>
  <main>
    <textarea aria-label="Song description"></textarea>
    <button role="switch" aria-checked="false" aria-label="Custom"
      onclick="this.setAttribute('aria-checked', this.getAttribute('aria-checked') === 'true' ? 'false' : 'true')">Custom</button>
    <input placeholder="Enter song title" maxlength="80">
    <textarea aria-label="Lyrics"></textarea>
    <textarea aria-label="Style of Music"></textarea>
    <button role="switch" aria-checked="false" aria-label="Instrumental"
      onclick="this.setAttribute('aria-checked', this.getAttribute('aria-checked') === 'true' ? 'false' : 'true')">Instrumental</button>
    <select aria-label="Model"><option>v4.5</option><option>v5</option></select>
    <button onclick="this.dataset.clicks = String(Number(this.dataset.clicks || 0) + 1)">Create</button>
  </main>
</body></html>
```

`tests/contract/test_create_page.py`:

```python
import pytest

from browser.locator_catalog import LocatorCatalog
from browser.pages.create_page import CreatePage
from core.exceptions import InputValidationError
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def _open(browser_page, catalog) -> CreatePage:
    await browser_page.goto(fixture_uri("create_form.html"))
    return CreatePage(browser_page, catalog)


async def test_fill_prompt_preserves_unicode_and_newlines(browser_page, catalog):
    page = await _open(browser_page, catalog)
    prompt = "비 오는 서울의 새벽 드라이브\n따뜻한 시티팝"
    await page.fill_prompt(prompt)  # 재독 검증 포함 — 예외 없으면 성공


async def test_truncated_title_raises(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.enable_custom_mode()
    with pytest.raises(InputValidationError):
        await page.fill_custom_fields("가" * 100, "lyrics", "style")  # maxlength 80


async def test_custom_fields_roundtrip(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.enable_custom_mode()
    await page.fill_custom_fields("여름 저녁", "첫 줄\n둘째 줄", "warm acoustic folk")


async def test_set_toggle_is_idempotent(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.set_instrumental(True)
    await page.set_instrumental(True)  # 이미 켜져 있으면 클릭하지 않음
    toggle = browser_page.get_by_role("switch", name="Instrumental")
    assert await toggle.get_attribute("aria-checked") == "true"
    await page.set_instrumental(False)
    assert await toggle.get_attribute("aria-checked") == "false"


async def test_click_create_once_clicks_exactly_once(browser_page, catalog):
    page = await _open(browser_page, catalog)
    await page.click_create_once()
    button = browser_page.get_by_role("button", name="Create")
    assert await button.get_attribute("data-clicks") == "1"


async def test_is_current(browser_page, catalog):
    page = await _open(browser_page, catalog)
    assert await page.is_current() is True
    await browser_page.goto(fixture_uri("logged_out.html"))
    assert await CreatePage(browser_page, catalog).is_current() is False
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_create_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-5-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.pages.create_page'`

- [ ] **Step 3: 최소 구현**

`browser/pages/create_page.py`:

```python
"""Create 화면 Page Object (스펙 §5, 2차 요구사항 §14.3).

화면 조작·입력 검증만 담당한다. 클릭 중복 방지 정책은 JobService의
ensure_can_submit이 결정하며, 이 클래스는 '1회 클릭 메서드'만 제공한다.
"""

from playwright.async_api import Page

from browser.locator_catalog import LocatorCatalog
from browser.pages.base_page import exists, find
from core.exceptions import InputValidationError


class CreatePage:
    def __init__(self, page: Page, catalog: LocatorCatalog):
        self._page = page
        self._catalog = catalog

    async def is_current(self) -> bool:
        return await exists(self._page, self._catalog, "create", "prompt_input")

    async def fill_prompt(self, prompt: str) -> None:
        await self._fill_verified("prompt_input", prompt)

    async def enable_custom_mode(self) -> None:
        await self._set_toggle("custom_mode_toggle", True)

    async def set_instrumental(self, enabled: bool) -> None:
        await self._set_toggle("instrumental_toggle", enabled)

    async def fill_custom_fields(self, title: str, lyrics: str, style: str) -> None:
        await self._fill_verified("title_input", title)
        await self._fill_verified("lyrics_input", lyrics)
        await self._fill_verified("style_input", style)

    async def click_create_once(self) -> None:
        button = await find(self._page, self._catalog, "create", "create_button")
        await button.click()

    async def _fill_verified(self, element: str, value: str) -> None:
        box = await find(self._page, self._catalog, "create", element)
        await box.fill(value)
        actual = await box.input_value()
        if actual != value:
            raise InputValidationError(
                f"{element} 입력 검증 실패: 요청 {len(value)}자, 실제 {len(actual)}자"
            )

    async def _set_toggle(self, element: str, enabled: bool) -> None:
        toggle = await find(self._page, self._catalog, "create", element)
        state = await toggle.get_attribute("aria-checked")
        if (state == "true") != enabled:
            await toggle.click()
            new_state = await toggle.get_attribute("aria-checked")
            if (new_state == "true") != enabled:
                raise InputValidationError(f"{element} 토글 전환 실패")
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_create_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-5-green.txt"`
Expected: 6 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-5-full.txt"`

```powershell
git add suno-browser-agent/browser/pages/create_page.py suno-browser-agent/tests/fixtures/create_form.html suno-browser-agent/tests/contract/test_create_page.py
git commit -m "feat(sp-a): Create 화면 Page Object 추가"
```

---

### Task 6: Capability 탐지와 suno_list_capabilities 도구

**Files:**
- Modify: `suno-browser-agent/resources/locators/suno.default.json` (create.model_selector 추가)
- Create: `suno-browser-agent/browser/capability_detector.py`
- Create: `suno-browser-agent/tools/info_tools.py`
- Modify: `suno-browser-agent/application/session_service.py` (detect_capabilities 추가)
- Modify: `suno-browser-agent/core/server.py` (info_tools 등록)
- Test: `suno-browser-agent/tests/contract/test_capability_detector.py`, `tests/unit/test_info_tools.py`

**Interfaces:**
- Produces:
  - 카탈로그 `create.model_selector`: `[{"by": "role", "role": "combobox", "name": "Model"}]`
  - `async detect(page, catalog) -> dict`: `{"models": [...], "modes": ["simple", "custom"?], "options": {"instrumental": bool}, "catalog_version": str}` — 화면 실탐지, 요소 없으면 빈 값(고정 Enum 금지)
  - `SessionService` Protocol에 `detect_capabilities()` 추가; `NullSessionService`는 `{"models": [], "modes": [], "options": {}, "catalog_version": None}`; `BrowserSessionService.detect_capabilities()`는 `open_browser()` 후 `detect()`
  - MCP 도구 `suno_list_capabilities` (Envelope, SunoBrowserError → fail)

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/contract/test_capability_detector.py`:

```python
import pytest

from browser.capability_detector import detect
from browser.locator_catalog import LocatorCatalog
from tests.contract.conftest import fixture_uri

pytestmark = pytest.mark.contract


async def test_detect_on_full_create_form(browser_page):
    catalog = LocatorCatalog.default()
    await browser_page.goto(fixture_uri("create_form.html"))
    caps = await detect(browser_page, catalog)
    assert caps == {
        "models": ["v4.5", "v5"],
        "modes": ["simple", "custom"],
        "options": {"instrumental": True},
        "catalog_version": "2026.07.1",
    }


async def test_detect_degrades_when_elements_missing(browser_page):
    catalog = LocatorCatalog.default()
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    caps = await detect(browser_page, catalog)
    assert caps["models"] == []
    assert caps["modes"] == ["simple"]
    assert caps["options"] == {"instrumental": False}
```

`tests/unit/test_info_tools.py`:

```python
from application.session_service import NullSessionService
from tools.info_tools import list_capabilities


async def test_null_capabilities_envelope():
    body = await list_capabilities(NullSessionService())
    assert body["success"] is True
    assert body["tool"] == "suno_list_capabilities"
    assert body["data"] == {
        "models": [], "modes": [], "options": {}, "catalog_version": None,
    }


async def test_tool_wraps_errors():
    from core.exceptions import BrowserLaunchError

    class Exploding:
        async def detect_capabilities(self):
            raise BrowserLaunchError("no chromium")

    body = await list_capabilities(Exploding())
    assert body["success"] is False
    assert body["error"]["code"] == "BROWSER_LAUNCH"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_capability_detector.py tests/unit/test_info_tools.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-6-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.capability_detector'`

- [ ] **Step 3: 최소 구현**

`resources/locators/suno.default.json`의 create 페이지에 요소 추가 (create_button 항목 앞):

```json
      "model_selector": [
        {"by": "role", "role": "combobox", "name": "Model"}
      ],
```

`browser/capability_detector.py`:

```python
"""화면 기반 Capability 탐지 (스펙 §7, 2차 요구사항 §11).

고정 Enum을 신뢰하지 않는다 — 현재 화면에서 선택 가능한 것만 보고한다.
"""

from playwright.async_api import Page

from browser.locator_catalog import LocatorCatalog
from browser.pages.base_page import exists, find
from core.exceptions import LocatorNotFoundError


async def detect(page: Page, catalog: LocatorCatalog) -> dict:
    modes = ["simple"]
    if await exists(page, catalog, "create", "custom_mode_toggle"):
        modes.append("custom")
    options = {
        "instrumental": await exists(page, catalog, "create", "instrumental_toggle"),
    }
    try:
        selector = await find(page, catalog, "create", "model_selector")
        texts = await selector.locator("option").all_text_contents()
        models = [t.strip() for t in texts if t.strip()]
    except LocatorNotFoundError:
        models = []
    return {
        "models": models,
        "modes": modes,
        "options": options,
        "catalog_version": catalog.version,
    }
```

`tools/info_tools.py`:

```python
"""Capability 조회 MCP 도구. Tool 계층은 브라우저를 직접 조작하지 않는다."""

from application.session_service import SessionService
from core.exceptions import SunoBrowserError
from core.result import fail, ok


async def list_capabilities(sessions: SessionService) -> dict:
    try:
        data = await sessions.detect_capabilities()
    except SunoBrowserError as exc:
        return fail("suno_list_capabilities", exc)
    return ok("suno_list_capabilities", data)


def register(mcp, sessions: SessionService) -> None:
    @mcp.tool()
    async def suno_list_capabilities() -> dict:
        """현재 Create 화면에서 탐지한 모델·모드·옵션을 반환한다."""
        return await list_capabilities(sessions)
```

`application/session_service.py`:
- `SessionService` Protocol에 `async def detect_capabilities(self) -> dict: ...` 추가
- `NullSessionService`에 추가:

```python
    async def detect_capabilities(self) -> dict:
        return {"models": [], "modes": [], "options": {}, "catalog_version": None}
```

- `BrowserSessionService`에 추가 (import: `from browser.capability_detector import detect`):

```python
    async def detect_capabilities(self) -> dict:
        await self.open_browser()
        page = await self._runtime.page()
        return await detect(page, self._catalog)
```

`core/server.py`: `from tools import info_tools, session_tools`로 바꾸고 `session_tools.register(...)` 아래에 `info_tools.register(mcp, sessions)` 추가. `tests/unit/test_server.py`의 등록 단언에 `assert "suno_list_capabilities" in names` 추가.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_capability_detector.py tests/unit/test_info_tools.py tests/unit/test_server.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-6-green.txt"`
Expected: 전부 PASS

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p3-task-6-full.txt"`

```powershell
git add suno-browser-agent/resources/locators/suno.default.json suno-browser-agent/browser/capability_detector.py suno-browser-agent/tools/info_tools.py suno-browser-agent/application/session_service.py suno-browser-agent/core/server.py suno-browser-agent/tests/contract/test_capability_detector.py suno-browser-agent/tests/unit/test_info_tools.py suno-browser-agent/tests/unit/test_server.py
git commit -m "feat(sp-a): Capability 탐지와 조회 도구 추가"
```

---

## Plan 3 완료 기준

- [ ] `python -m pytest -q` 전체 통과 (browser 마커만 skipped)
- [ ] `python -m pytest -m contract -q` — create_page·capability 포함 전체 contract 통과
- [ ] 상태 전환과 이벤트가 단일 트랜잭션 (저장 실패 시 인메모리 복원 검증)
- [ ] `suno_list_capabilities`가 서버에 등록되고 Null 경로 Envelope 정상
- [ ] 커밋 6개(태스크당 1개), TDD 아티팩트 `.superpowers/sdd/p3-task-*.txt` 존재

## 스펙 커버리지 (Plan 3 기준)

| 스펙 요구 | 커버 |
|---|---|
| §5 입력 후 재독 검증(잘림·유니코드) | Task 5 |
| §6 `suno_list_capabilities` | Task 6 |
| §7 화면 기반 Capability(고정 Enum 금지), 마스킹 보강 | Task 6, 2 |
| Plan 1·2 최종 리뷰 이관: 트랜잭션 원자성, ambiguous 정책, 동시성 가드, 타입 힌트 | Task 1, 3, 4 |
| 나머지 (Workflow·Job 도구·워커 → Plan 4, 결과·다운로드 → Plan 5, 복구·패키징·E2E → Plan 6) | 후속 계획 |
