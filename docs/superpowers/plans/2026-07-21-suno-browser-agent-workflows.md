# SP-A MySuno Browser Agent — Plan 5/7: 생성 워크플로와 워커 (Workflows & Worker)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Job 워커 루프와 Simple/Custom 생성 워크플로(로그인 확인 → 입력 → 승인 → 1회 제출)를 구축하고, Job MCP 도구 7종(`suno_generate_music`/`suno_generate_custom_music`/`suno_approve_task`/`suno_resume_task`/`suno_get_task`/`suno_list_tasks`/`suno_cancel_task`)을 배선한다. 결과 감시·다운로드는 Plan 6이다 — 이 계획의 워커는 `WAITING_FOR_GENERATION`에서 멈춘다.

**Architecture:** `JobWorker`(application 계층)가 큐를 소비하는 유일한 실행자다. 브라우저 상호작용 락을 `BrowserRuntime.interaction_lock` 단일 지점으로 옮겨 워커와 세션 서비스가 공유한다. 승인·개입은 Job을 "주차"시키고, approve/resume 도구가 상태를 되돌린 뒤 워커를 깨운다. Create 클릭 전 `ensure_can_submit`과 DB 선(先)커밋은 워크플로 계약이다(스펙 §5).

**Tech Stack:** 기존과 동일. **Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`

## Plan 4 최종 리뷰 선행 태스크 반영 지도

| 선행 항목 | 반영 태스크 |
|---|---|
| #1 SessionStatus core 이동(역방향 import 해소) | Task 1 |
| #2 워커–세션 브라우저 조작 락 공유 | Task 2 |
| #3 SQLite 단일 커넥션·repo 공유 조립 | Task 3 |
| #4 resume_job이 resume_state 단일 진실 복귀 | Task 7 |
| #5 SUBMITTING 전 ensure_can_submit 계약 | Task 6 |
| #6 Protocol 확장·DTO 승격 | Task 8 (dict 유지 결정 — 하단 결정 사항 참조) |
| #7 repo 하위 호환 3종 존폐 | Task 8 |
| #8 state_machine 분기 병합 (선택) | Task 8 |

**결정 사항(스펙 오너):** 도구 반환은 이미 `Envelope.data: dict` 규약이므로 Protocol의 dict 반환을 유지하고, DTO 승격은 하지 않는다(YAGNI — Envelope가 이미 Pydantic 검증층이다). 대신 `SunoBrowserClient` Protocol에 `approve_job(job_id)`를 추가해 7메서드로 확정한다.

## Global Constraints

- Plan 1~4의 Global Constraints 전부 승계. **TDD 증거 Tee-Object 캡처 필수, 캡처 txt 편집 절대 금지.**
- Create 클릭은 Job당 최대 1회: `SUBMITTING` 전환(DB 커밋) → `ensure_can_submit` → `mark_submit_attempted` → 클릭 순서를 어떤 워크플로도 우회하지 않는다(스펙 §5, 2차 요구사항 §12.3·§13).
- 워커는 동시 1개 Job만 처리한다(스펙 §3.1). 브라우저 상호작용은 반드시 `interaction_lock` 안에서 수행한다.
- CAPTCHA·로그인은 판별만 — 워커는 `USER_ACTION_REQUIRED`로 주차하고 절대 우회하지 않는다.
- 실제 Suno 접속은 자동 테스트 금지. 워크플로 contract 테스트는 로컬 fixture URL을 `create_url`로 주입한다.
- Job 도구 응답에 가사·프롬프트 전문을 기본 포함하지 않는다(2차 요구사항 §21.2 — request 요약은 제목·유형만).

---

### Task 1: SessionStatus를 core로 이동 (아키텍처 가드 테스트 포함)

**Files:**
- Modify: `suno-browser-agent/core/types.py` (SessionStatus 추가)
- Modify: `suno-browser-agent/application/session_service.py`, `browser/client.py` (import 교체)
- Test: `suno-browser-agent/tests/unit/test_architecture.py` (신규)

**Interfaces:**
- Produces: `core.types.SessionStatus`(기존 dataclass 그대로 이동). `application/session_service.py`는 `from core.types import SessionStatus`로 재노출(기존 import 경로 호환: `from application.session_service import SessionStatus` 유지 — 테스트·도구 코드 무수정). `browser/client.py`는 core에서만 import — browser→application 역방향 의존 제거. 신규 아키텍처 가드 테스트가 browser 계층의 application import를 영구 차단.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_architecture.py`:

```python
import ast
from pathlib import Path

BROWSER_DIR = Path(__file__).resolve().parent.parent.parent / "browser"


def _imported_modules(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_browser_layer_never_imports_application():
    violations = []
    for py_file in BROWSER_DIR.rglob("*.py"):
        for module in _imported_modules(py_file):
            if module == "application" or module.startswith("application."):
                violations.append(f"{py_file.name}: {module}")
    assert violations == []
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_architecture.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-1-red.txt"`
Expected: FAIL — `client.py: application.session_service`

- [ ] **Step 3: 최소 구현**

`core/types.py` 끝에 추가 (import에 `from dataclasses import dataclass` 추가):

```python
@dataclass(frozen=True)
class SessionStatus:
    browser_running: bool
    logged_in: str  # "yes" | "no" | "unknown"
    requires_user_action: bool
    profile_locked: bool
```

`application/session_service.py`: 기존 `SessionStatus` dataclass 정의를 삭제하고 `from core.types import SessionStatus`로 교체(모듈은 이를 재노출하므로 기존 소비자 경로 유지). `browser/client.py`: `from application.session_service import SessionStatus` → `from core.types import SessionStatus`.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_architecture.py tests/unit/test_session_service.py tests/unit/test_client_protocol.py tests/unit/test_server.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-1-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-1-full.txt"`

```powershell
git add suno-browser-agent/core/types.py suno-browser-agent/application/session_service.py suno-browser-agent/browser/client.py suno-browser-agent/tests/unit/test_architecture.py
git commit -m "fix(sp-a): 세션 상태 타입을 core로 이동"
```

---

### Task 2: 브라우저 상호작용 락을 runtime으로 일원화

**Files:**
- Modify: `suno-browser-agent/browser/runtime.py`
- Modify: `suno-browser-agent/application/session_service.py`
- Test: `suno-browser-agent/tests/unit/test_session_service.py` (수정 최소), `tests/unit/test_runtime.py` (추가)

**Interfaces:**
- Produces: `BrowserRuntime.interaction_lock: asyncio.Lock`(속성) — "브라우저 화면을 읽거나 조작하는 모든 구간"의 단일 락. `BrowserSessionService`는 자체 `_svc_lock`을 제거하고 이 락을 사용한다. Task 5의 `JobWorker`도 같은 락으로 브라우저 단계를 감싼다. `_op_lock`(start/stop 수명 주기)은 별개로 유지 — interaction 구간 안에서 start()가 호출될 수 있으므로 두 락의 획득 순서는 항상 `interaction_lock → _op_lock` 단방향이다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_runtime.py` 끝에 추가:

```python
def test_interaction_lock_is_shared_property(tmp_path):
    runtime = BrowserRuntime(_settings(tmp_path))
    assert isinstance(runtime.interaction_lock, asyncio.Lock)
    assert runtime.interaction_lock is runtime.interaction_lock
```

`tests/unit/test_session_service.py`의 `test_service_calls_are_serialized`는 그대로 유지된다(직렬화 의미론 불변 — 락의 소유 위치만 이동).

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-2-red.txt"`
Expected: 신규 FAIL — `AttributeError: 'BrowserRuntime' object has no attribute 'interaction_lock'`

- [ ] **Step 3: 최소 구현**

`browser/runtime.py` `__init__`에 `self._interaction_lock = asyncio.Lock()` 추가 + 속성:

```python
    @property
    def interaction_lock(self) -> asyncio.Lock:
        """화면 판독·조작 구간의 단일 직렬화 지점.

        세션 서비스와 JobWorker가 공유한다. 획득 순서는 항상
        interaction_lock -> _op_lock 단방향(역순 금지 — 데드락 방지).
        """
        return self._interaction_lock
```

`application/session_service.py`: `self._svc_lock = asyncio.Lock()` 제거, 세 공개 메서드의 `async with self._svc_lock:` → `async with self._runtime.interaction_lock:`. NullSessionService는 락이 필요 없으므로 불변.

주의: 기존 `test_service_calls_are_serialized`의 `SlowRuntime`은 `interaction_lock` 속성이 없으므로 fake에 다음을 추가해야 한다 — 테스트 파일의 `SlowRuntime` 클래스에:

```python
    def __init__(self):
        self.active = 0
        self.max_active = 0
        self._running = False
        self.interaction_lock = asyncio.Lock()
```

(`FakeRuntime`도 동일하게 `self.interaction_lock = asyncio.Lock()` 한 줄 추가 — `__init__` 시그니처 불변.)

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-2-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-2-full.txt"`

```powershell
git add suno-browser-agent/browser/runtime.py suno-browser-agent/application/session_service.py suno-browser-agent/tests/unit/test_runtime.py suno-browser-agent/tests/unit/test_session_service.py
git commit -m "fix(sp-a): 브라우저 상호작용 락을 런타임으로 일원화"
```

---

### Task 3: AppContext — 단일 커넥션·서비스 공유 조립

**Files:**
- Create: `suno-browser-agent/application/app_context.py`
- Modify: `suno-browser-agent/core/server.py`
- Test: `suno-browser-agent/tests/unit/test_app_context.py` (신규)

**Interfaces:**
- Produces: `AppContext` dataclass: `settings, runtime, catalog, repo, job_service, sessions` + `classmethod build(settings) -> AppContext` — **커넥션 1개**로 repo를 만들고 JobService·BrowserSessionService가 같은 repo를 공유한다(MAX+1 시퀀스 전제 유지). `build_server(settings, sessions=None)`는 내부적으로 `AppContext.build`를 쓰되 기존 시그니처·동작(조립만, 브라우저 미기동) 유지. Task 5~7의 워커·도구가 이 컨텍스트를 소비한다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_app_context.py`:

```python
from application.app_context import AppContext
from core.config import Settings


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


def test_build_shares_single_repo(tmp_path):
    ctx = AppContext.build(_settings(tmp_path))
    assert ctx.job_service.repo is ctx.repo
    assert ctx.sessions._repo is ctx.repo
    assert ctx.runtime.running is False  # 조립만으로 브라우저 미기동


def test_build_uses_catalog_version(tmp_path):
    ctx = AppContext.build(_settings(tmp_path))
    job = ctx.job_service.create_job(
        __import__("core.types", fromlist=["JobType"]).JobType.GENERATE,
        {"prompt": "x"},
    )
    assert job.locator_catalog_version == ctx.catalog.version
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_app_context.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-3-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'application.app_context'`

- [ ] **Step 3: 최소 구현**

`application/app_context.py`:

```python
"""애플리케이션 조립 컨텍스트 (스펙 §4.1 단일 프로세스 소유).

SQLite 커넥션은 프로세스에 1개다 — job_events의 MAX+1 시퀀스 전제
(persistence/repositories.py 참조)를 지키기 위해 repo를 전 서비스가 공유한다.
"""

from dataclasses import dataclass

from application.job_service import JobService
from application.session_service import BrowserSessionService
from browser.locator_catalog import LocatorCatalog
from browser.runtime import BrowserRuntime
from core import __version__
from core.config import Settings
from persistence.database import connect
from persistence.repositories import JobRepository


@dataclass
class AppContext:
    settings: Settings
    runtime: BrowserRuntime
    catalog: LocatorCatalog
    repo: JobRepository
    job_service: JobService
    sessions: BrowserSessionService

    @classmethod
    def build(cls, settings: Settings) -> "AppContext":
        runtime = BrowserRuntime(settings)
        catalog = LocatorCatalog.default()
        repo = JobRepository(connect(settings.db_path))
        job_service = JobService(
            repo, app_version=__version__, catalog_version=catalog.version
        )
        sessions = BrowserSessionService(runtime, catalog, repo=repo)
        return cls(
            settings=settings,
            runtime=runtime,
            catalog=catalog,
            repo=repo,
            job_service=job_service,
            sessions=sessions,
        )
```

`core/server.py`의 기본 조립 블록을 교체:

```python
    if sessions is None:
        from application.app_context import AppContext

        sessions = AppContext.build(settings).sessions
```

(이 시점에는 서버가 sessions만 소비한다 — Task 7에서 ctx 전체를 소비하도록 확장한다.)

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_app_context.py tests/unit/test_server.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-3-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-3-full.txt"`

```powershell
git add suno-browser-agent/application/app_context.py suno-browser-agent/core/server.py suno-browser-agent/tests/unit/test_app_context.py
git commit -m "feat(sp-a): 단일 커넥션 공유 조립 컨텍스트 추가"
```

---

### Task 4: Job 조회·취소 도구 (suno_get_task / suno_list_tasks / suno_cancel_task)

**Files:**
- Create: `suno-browser-agent/tools/task_tools.py`
- Test: `suno-browser-agent/tests/unit/test_task_tools.py` (신규)

**Interfaces:**
- Produces:
  - `job_summary(job) -> dict`: id/type/state/current_step/requires_user_action/user_action_reason/resume_state/approval_required/approved_at/submit_attempted_at/submit_confirmed/error_code/error_message/retry_count/created_at/updated_at/started_at/completed_at + `title`(request_json에서 title 또는 prompt 앞 40자만 — 가사·프롬프트 전문 미포함)
  - `async get_task(job_service, job_id) -> dict`(Envelope; 없으면 `PersistenceError`가 아니라 `success=False, error.code="JOB_NOT_FOUND"` — 신규 예외 `JobNotFoundError`를 `core/exceptions.py`에 추가, user_actionable=False)
  - `async list_tasks(job_service, state=None, limit=20) -> dict`
  - `async cancel_task(job_service, job_id) -> dict` — 비터미널이면 CANCELLED 전환. 응답 data에 `"submitted": bool`(submit_attempted_at 존재)을 포함하고, 제출된 Job은 "로컬 추적만 중단"임을 message로 명시(스펙 §6). 터미널이면 `InvalidStateTransitionError` → fail Envelope
  - `register(mcp, job_service)`
- Consumes: `JobService.repo.get/list_jobs`, `JobService.transition`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_task_tools.py`:

```python
import pytest

from application.job_service import JobService
from core.types import JobState, JobType
from persistence.database import connect
from persistence.repositories import JobRepository
from tools.task_tools import cancel_task, get_task, job_summary, list_tasks


@pytest.fixture
def service(tmp_path):
    conn = connect(tmp_path / "tools.sqlite3")
    yield JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    conn.close()


def test_job_summary_excludes_full_prompt(service):
    long_prompt = "비 오는 서울 " * 50
    job = service.create_job(JobType.GENERATE, {"prompt": long_prompt})
    summary = job_summary(job)
    assert len(summary["title"]) <= 40
    assert "request_json" not in summary
    assert summary["state"] == "queued"


async def test_get_task_returns_envelope(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await get_task(service, job.id)
    assert body["success"] is True
    assert body["data"]["id"] == job.id


async def test_get_task_missing_id(service):
    body = await get_task(service, "job_missing")
    assert body["success"] is False
    assert body["error"]["code"] == "JOB_NOT_FOUND"


async def test_list_tasks_filters_state(service):
    a = service.create_job(JobType.GENERATE, {"prompt": "a"})
    service.transition(a, JobState.STARTING_BROWSER)
    service.create_job(JobType.GENERATE, {"prompt": "b"})
    body = await list_tasks(service, state="queued")
    assert [j["title"] for j in body["data"]["jobs"]] == ["b"]


async def test_cancel_unsubmitted(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await cancel_task(service, job.id)
    assert body["success"] is True
    assert body["data"]["submitted"] is False
    assert service.repo.get(job.id).state == JobState.CANCELLED


async def test_cancel_completed_fails(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING, JobState.COMPLETED,
    ):
        service.transition(job, s)
    body = await cancel_task(service, job.id)
    assert body["success"] is False
    assert body["error"]["code"] == "INVALID_STATE_TRANSITION"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_task_tools.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-4-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'tools.task_tools'`

- [ ] **Step 3: 최소 구현**

`core/exceptions.py` 끝에 추가:

```python
class JobNotFoundError(SunoBrowserError):
    pass
```

`tools/task_tools.py`:

```python
"""Job 조회·취소 MCP 도구 (스펙 §6). 상태 변경은 JobService 경유만."""

import json

from application.job_service import JobService
from core.exceptions import (
    InputValidationError,
    JobNotFoundError,
    SunoBrowserError,
)
from core.result import fail, ok
from core.types import JobState
from persistence.models import Job

_TITLE_LIMIT = 40


def job_summary(job: Job) -> dict:
    request = json.loads(job.request_json)
    title = (request.get("title") or request.get("prompt") or "")[:_TITLE_LIMIT]
    return {
        "id": job.id,
        "type": job.type.value,
        "state": job.state.value,
        "title": title,
        "current_step": job.current_step,
        "requires_user_action": job.requires_user_action,
        "user_action_reason": job.user_action_reason,
        "resume_state": job.resume_state,
        "approval_required": job.approval_required,
        "approved_at": job.approved_at,
        "submit_attempted_at": job.submit_attempted_at,
        "submit_confirmed": job.submit_confirmed,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "retry_count": job.retry_count,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }


def _load(job_service: JobService, job_id: str) -> Job:
    job = job_service.repo.get(job_id)
    if job is None:
        raise JobNotFoundError(f"작업을 찾을 수 없음: {job_id}")
    return job


async def get_task(job_service: JobService, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
    except SunoBrowserError as exc:
        return fail("suno_get_task", exc)
    return ok("suno_get_task", job_summary(job))


async def list_tasks(
    job_service: JobService, state: str | None = None, limit: int = 20
) -> dict:
    try:
        state_filter = JobState(state) if state else None
    except ValueError:
        return fail(
            "suno_list_tasks",
            InputValidationError(f"알 수 없는 상태 필터: {state}"),
        )
    jobs = job_service.repo.list_jobs(state=state_filter, limit=limit)
    return ok("suno_list_tasks", {"jobs": [job_summary(j) for j in jobs]})


async def cancel_task(job_service: JobService, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
        job_service.transition(job, JobState.CANCELLED)
    except SunoBrowserError as exc:
        return fail("suno_cancel_task", exc)
    submitted = job.submit_attempted_at is not None
    data = job_summary(job)
    data["submitted"] = submitted
    if submitted:
        data["note"] = "이미 제출된 작업 — Suno 생성 자체는 취소되지 않으며 로컬 추적만 중단됨"
    return ok("suno_cancel_task", data)


def register(mcp, job_service: JobService) -> None:
    @mcp.tool()
    async def suno_get_task(job_id: str) -> dict:
        """로컬 Job의 상태·단계·오류를 조회한다."""
        return await get_task(job_service, job_id)

    @mcp.tool()
    async def suno_list_tasks(state: str | None = None, limit: int = 20) -> dict:
        """Job 목록을 조회한다 (state 필터 선택)."""
        return await list_tasks(job_service, state, limit)

    @mcp.tool()
    async def suno_cancel_task(job_id: str) -> dict:
        """미제출 Job을 취소한다. 제출된 Job은 로컬 추적만 중단된다."""
        return await cancel_task(job_service, job_id)
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_task_tools.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-4-green.txt"`
Expected: 7 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-4-full.txt"`

```powershell
git add suno-browser-agent/core/exceptions.py suno-browser-agent/tools/task_tools.py suno-browser-agent/tests/unit/test_task_tools.py
git commit -m "feat(sp-a): Job 조회·취소 도구 추가"
```

---

### Task 5: JobWorker 골격 — 세션 확인과 주차(Parking)

**Files:**
- Create: `suno-browser-agent/application/worker.py`
- Test: `suno-browser-agent/tests/unit/test_worker.py` (신규)

**Interfaces:**
- Produces: `JobWorker(ctx: AppContext, create_url: str = SUNO_CREATE_URL)`:
  - `ensure_started()` — asyncio.Task lazy 기동(이미 돌면 no-op), `wake()` — 이벤트 셋
  - `async run()` — 루프: `_next_job()`(QUEUED 최신순 1개, 또는 approved_at 있는 AWAITING_APPROVAL, 또는 없음) → `process(job)` → 없으면 wake 대기
  - `async process(job)` — 상태 핸들러 dispatch. **핸들러 모델: 각 핸들러는 "현재 상태의 활동"을 수행하고 다음 상태로 전진시킨다** — 이 모델이어야 resume으로 CHECKING_LOGIN에 복귀했을 때 로그인 재검증(probe)이 다시 수행된다(스펙 §5 "사용자 조치 후 화면 재검증"). 이 태스크 범위: QUEUED(전진만)·STARTING_BROWSER(기동)·CHECKING_LOGIN(probe → UAR 주차 또는 NAVIGATING 전진)까지. `_handlers`에 없는 상태를 만나면 주차(반환)한다.
  - 모든 브라우저 단계는 `async with self._ctx.runtime.interaction_lock:` 안에서 수행.
  - 예외 처리: `SunoBrowserError` → `transition(FAILED, error=...)`, 그 외 예외 → `NavigationError`로 래핑 후 FAILED (워커는 죽지 않고 다음 Job으로).
- Consumes: `AppContext`, `probe`, `goto`, `runtime.page/start`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_worker.py`:

```python
import asyncio

import pytest

from application.app_context import AppContext
from application.worker import JobWorker
from core.config import Settings
from core.types import JobState, JobType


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
    import application.worker as worker_module
    from browser.pages.login_page import SessionProbe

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


async def test_worker_advances_to_navigating_when_logged_in(ctx, monkeypatch):
    import application.worker as worker_module
    from browser.pages.login_page import SessionProbe

    async def fake_probe(page, catalog):
        return SessionProbe("yes", None)

    async def fake_goto(page, url):
        return None

    monkeypatch.setattr(worker_module, "probe", fake_probe)
    monkeypatch.setattr(worker_module, "goto", fake_goto)
    worker = JobWorker(ctx, create_url="about:blank")
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    # Task 5 범위: NAVIGATING 이후 핸들러가 없어 그 상태로 주차된다
    assert ctx.repo.get(job.id).state == JobState.NAVIGATING


async def test_worker_fails_job_on_unexpected_error(ctx, monkeypatch):
    import application.worker as worker_module

    async def boom_probe(page, catalog):
        raise RuntimeError("weird")

    monkeypatch.setattr(worker_module, "probe", boom_probe)
    worker = JobWorker(ctx, create_url="about:blank")
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    await worker.process(job)
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.FAILED
    assert loaded.error_code == "NAVIGATION"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-5-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'application.worker'`

- [ ] **Step 3: 최소 구현**

`application/worker.py`:

```python
"""Job 워커 (스펙 §3.1 동시 1개). 브라우저 상호작용의 유일한 실행자.

승인·개입은 Job을 '주차'시킨다 — approve/resume 도구가 상태를 되돌리고
wake()로 깨우면 워커가 이어서 처리한다. CAPTCHA·로그인은 판별만 하고
USER_ACTION_REQUIRED로 넘긴다(우회 금지, 스펙 §3.2).
"""

import asyncio
import logging

from application.app_context import AppContext
from browser.pages.base_page import goto
from browser.pages.login_page import probe
from core.config import SUNO_CREATE_URL
from core.exceptions import NavigationError, SunoBrowserError
from core.types import JobState, JobType
from persistence.models import Job

logger = logging.getLogger(__name__)


class JobWorker:
    def __init__(self, ctx: AppContext, create_url: str = SUNO_CREATE_URL):
        self._ctx = ctx
        self._create_url = create_url
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._handlers = {
            JobState.QUEUED: self._to_starting,
            JobState.STARTING_BROWSER: self._start_browser,
            JobState.CHECKING_LOGIN: self._check_login,
        }

    # ── 수명 주기 ────────────────────────────────────────────────

    def ensure_started(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self.run())

    def wake(self) -> None:
        self._wake.set()

    async def run(self) -> None:
        while True:
            job = self._next_job()
            if job is None:
                self._wake.clear()
                await self._wake.wait()
                continue
            await self.process(job)

    def _next_job(self) -> Job | None:
        queued = self._ctx.repo.list_jobs(state=JobState.QUEUED, limit=1)
        if queued:
            return queued[0]
        approved = [
            j
            for j in self._ctx.repo.list_jobs(
                state=JobState.AWAITING_APPROVAL, limit=20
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
                await handler(job)
        except SunoBrowserError as exc:
            svc.transition(job, JobState.FAILED, error=exc)
        except Exception as exc:  # noqa: BLE001 - 워커는 죽지 않는다
            logger.exception("worker unexpected error job=%s", job.id)
            svc.transition(
                job, JobState.FAILED, error=NavigationError(str(exc))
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
            return
        svc.transition(job, JobState.NAVIGATING, current_step="navigate")
```

주의(구현자): 핸들러 모델은 "각 핸들러 = 그 상태의 활동 수행 후 다음 상태로 전진"이다. 그래서 resume으로 CHECKING_LOGIN에 복귀하면 `_check_login`이 probe를 **다시** 수행한다(스펙 §5 재검증). UAR 주차 후에는 `_handlers`에 USER_ACTION_REQUIRED 키가 없어 자연히 반환된다. `goto` import는 Task 6에서 사용된다(이 태스크에서는 미사용이어도 유지).

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-5-green.txt"`
Expected: 3 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-5-full.txt"`

```powershell
git add suno-browser-agent/application/worker.py suno-browser-agent/tests/unit/test_worker.py
git commit -m "feat(sp-a): Job 워커 골격과 세션 주차 추가"
```

---

### Task 6: 생성 워크플로 — 입력·승인·1회 제출

**Files:**
- Modify: `suno-browser-agent/application/worker.py`
- Test: `suno-browser-agent/tests/contract/test_worker_flow.py` (신규)

**Interfaces:**
- Produces: `_handlers`에 추가 — `NAVIGATING: _navigate`, `FILLING_FORM: _fill_and_gate`, `AWAITING_APPROVAL: _submit_if_approved`. `SUBMITTING` 키는 없음(제출은 `_do_submit`이 완결).
  - `_navigate`(NAVIGATING의 활동): `goto(page, create_url)` → FILLING_FORM 전진
  - `_fill_and_gate`(FILLING_FORM의 활동): `CreatePage`로 simple(prompt+instrumental) 또는 custom(제목·가사·스타일+instrumental) 입력(재독 검증 포함) 후, `approval_required && approved_at is None`이면 AWAITING_APPROVAL 전진(다음 루프에서 주차), 아니면 즉시 `_do_submit(job)`
  - `_submit_if_approved`(AWAITING_APPROVAL의 활동): `approved_at is None`이면 반환 — dispatch 루프의 "핸들러 실행 전후 상태 불변 → 주차" 가드로 탈출(무한루프 방지, 이 태스크에서 process 루프에 가드 추가)
  - `_do_submit`: **계약 순서** — ① `transition(SUBMITTING)`(DB 커밋) → ② `ensure_can_submit(job)` → ③ `mark_submit_attempted` → ④ `interaction_lock` 안에서 `CreatePage.click_create_once()` → ⑤ `transition(WAITING_FOR_GENERATION)` (submit_confirmed는 Plan 6의 결과 감시가 설정)
- Consumes: `CreatePage`, `ensure_can_submit`, `mark_submit_attempted`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/contract/test_worker_flow.py` (헤드리스 Chromium + create_form fixture — 실제 화면 입력·클릭 검증):

```python
import pytest

from application.app_context import AppContext
from application.worker import JobWorker
from core.config import Settings
from core.types import JobState, JobType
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
    context = AppContext.build(
        Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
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
    from persistence.models import utcnow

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
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_worker_flow.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-6-red.txt"`
Expected: FAIL — Job이 NAVIGATING에서 멈춤 (`_fill_form` 핸들러 부재)

- [ ] **Step 3: 최소 구현**

`application/worker.py` — import에 `import json`, `from browser.pages.create_page import CreatePage` 추가. `__init__`의 `_handlers`에 추가:

```python
            JobState.NAVIGATING: self._navigate,
            JobState.FILLING_FORM: self._fill_and_gate,
            JobState.AWAITING_APPROVAL: self._submit_if_approved,
```

`process()`의 dispatch 루프를 "상태 불변이면 주차"로 보강:

```python
            while True:
                handler = self._handlers.get(job.state)
                if handler is None:
                    return
                before = job.state
                await handler(job)
                if job.state == before:
                    return  # 핸들러가 전진하지 못함 = 주차 (승인 대기 등)
```

핸들러 추가:

```python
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
```

주의: `_fill_and_gate`에서 `_do_submit` 경유 시 상태가 FILLING_FORM→SUBMITTING→WAITING_FOR_GENERATION으로 전진하므로 루프의 "상태 불변" 주차에 걸리지 않는다. AWAITING_APPROVAL 전진 직후에는 다음 루프에서 `_submit_if_approved`가 approved_at 없음 → 상태 불변 → 주차된다. 승인 후 재개된 process는 AWAITING_APPROVAL 핸들러에서 바로 `_do_submit`한다(입력값은 승인 대기 동안 BUSY 가드가 보존).

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_worker_flow.py tests/unit/test_worker.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-6-green.txt"`
Expected: 계약 3개 + 기존 unit 3개 전부 PASS

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-6-full.txt"`

```powershell
git add suno-browser-agent/application/worker.py suno-browser-agent/tests/contract/test_worker_flow.py
git commit -m "feat(sp-a): 생성 워크플로 입력·승인·1회 제출 구현"
```

---

### Task 7: 생성·승인·재개 도구와 서버 배선

**Files:**
- Create: `suno-browser-agent/tools/audio_tools.py`
- Modify: `suno-browser-agent/core/server.py`
- Test: `suno-browser-agent/tests/unit/test_audio_tools.py` (신규), `tests/unit/test_server.py` (단언 추가)

**Interfaces:**
- Produces:
  - `async generate_music(ctx_like, prompt, instrumental=False, require_approval=None) -> dict` — `job_service.create_job(GENERATE, {...}, approval_required=require_approval if not None else settings.require_approval_before_create)` 후 `worker.ensure_started(); worker.wake()`; data는 `job_summary` + `requires_user_action=False`
  - `async generate_custom_music(ctx_like, title, lyrics, style, instrumental=False, require_approval=None) -> dict`
  - `async approve_task(ctx_like, job_id) -> dict` — 상태가 AWAITING_APPROVAL이 아니면 `InvalidStateTransitionError` fail; 맞으면 `approved_at=utcnow()` 저장(repo.save) + wake
  - `async resume_task(ctx_like, job_id) -> dict` — 상태가 USER_ACTION_REQUIRED가 아니면 fail; `job.resume_state`로 transition(단일 진실 — 검증은 JobService가 수행) + wake
  - `register(mcp, ctx, worker)` — 4개 도구 등록. `build_server`가 `AppContext`·`JobWorker`를 조립하고 session/info/task/audio 도구 전부 등록. worker 주입 시 도구가 `ensure_started()`를 호출하므로 서버 조립만으로는 워커도 미기동.
  - `ctx_like`: 테스트 용이성을 위해 도구 함수는 `(job_service, settings, worker)`를 개별 인자로 받는다 — 정확한 시그니처는 Step 3 코드가 기준.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_audio_tools.py`:

```python
import pytest

from application.job_service import JobService
from core.config import Settings
from core.types import JobState, JobType
from persistence.database import connect
from persistence.models import utcnow
from persistence.repositories import JobRepository
from tools.audio_tools import (
    approve_task,
    generate_custom_music,
    generate_music,
    resume_task,
)


class _FakeWorker:
    def __init__(self):
        self.started = 0
        self.woken = 0

    def ensure_started(self):
        self.started += 1

    def wake(self):
        self.woken += 1


@pytest.fixture
def env(tmp_path):
    conn = connect(tmp_path / "audio.sqlite3")
    service = JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    worker = _FakeWorker()
    yield service, settings, worker
    conn.close()


async def test_generate_music_enqueues_and_wakes(env):
    service, settings, worker = env
    body = await generate_music(service, settings, worker, prompt="rainy jazz")
    assert body["success"] is True
    assert body["data"]["state"] == "queued"
    assert body["data"]["approval_required"] is True  # settings 기본값
    assert worker.started == 1 and worker.woken == 1


async def test_generate_custom_respects_require_approval_override(env):
    service, settings, worker = env
    body = await generate_custom_music(
        service, settings, worker,
        title="t", lyrics="l", style="s", require_approval=False,
    )
    assert body["data"]["approval_required"] is False


async def test_approve_task_sets_timestamp_and_wakes(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for s in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.AWAITING_APPROVAL,
    ):
        service.transition(job, s)
    body = await approve_task(service, worker, job.id)
    assert body["success"] is True
    assert service.repo.get(job.id).approved_at is not None
    assert worker.woken == 1


async def test_approve_wrong_state_fails(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await approve_task(service, worker, job.id)
    assert body["success"] is False
    assert body["error"]["code"] == "INVALID_STATE_TRANSITION"


async def test_resume_task_returns_to_interruption_point(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(job, JobState.USER_ACTION_REQUIRED, reason="captcha")
    body = await resume_task(service, worker, job.id)
    assert body["success"] is True
    assert service.repo.get(job.id).state == JobState.CHECKING_LOGIN
    assert worker.woken == 1


async def test_resume_wrong_state_fails(env):
    service, settings, worker = env
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    body = await resume_task(service, worker, job.id)
    assert body["success"] is False
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_audio_tools.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-7-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'tools.audio_tools'`

- [ ] **Step 3: 최소 구현**

`tools/audio_tools.py`:

```python
"""생성·승인·재개 MCP 도구 (스펙 §6). Tool 계층은 브라우저를 직접 조작하지 않는다."""

from application.job_service import JobService
from core.config import Settings
from core.exceptions import (
    InvalidStateTransitionError,
    JobNotFoundError,
    SunoBrowserError,
)
from core.result import fail, ok
from core.types import JobState, JobType
from persistence.models import utcnow
from tools.task_tools import job_summary


def _load(job_service: JobService, job_id: str):
    job = job_service.repo.get(job_id)
    if job is None:
        raise JobNotFoundError(f"작업을 찾을 수 없음: {job_id}")
    return job


async def generate_music(
    job_service: JobService,
    settings: Settings,
    worker,
    prompt: str,
    instrumental: bool = False,
    require_approval: bool | None = None,
) -> dict:
    approval = (
        settings.require_approval_before_create
        if require_approval is None
        else require_approval
    )
    job = job_service.create_job(
        JobType.GENERATE,
        {"prompt": prompt, "instrumental": instrumental},
        approval_required=approval,
    )
    worker.ensure_started()
    worker.wake()
    return ok("suno_generate_music", job_summary(job))


async def generate_custom_music(
    job_service: JobService,
    settings: Settings,
    worker,
    title: str,
    lyrics: str,
    style: str,
    instrumental: bool = False,
    require_approval: bool | None = None,
) -> dict:
    approval = (
        settings.require_approval_before_create
        if require_approval is None
        else require_approval
    )
    job = job_service.create_job(
        JobType.CUSTOM_GENERATE,
        {
            "title": title,
            "lyrics": lyrics,
            "style": style,
            "instrumental": instrumental,
        },
        approval_required=approval,
    )
    worker.ensure_started()
    worker.wake()
    return ok("suno_generate_custom_music", job_summary(job))


async def approve_task(job_service: JobService, worker, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
        if job.state != JobState.AWAITING_APPROVAL:
            raise InvalidStateTransitionError(
                f"{job_id}: 승인 대기 상태가 아님 ({job.state.value})"
            )
    except SunoBrowserError as exc:
        return fail("suno_approve_task", exc)
    job.approved_at = utcnow()
    job_service.repo.save(job)
    worker.ensure_started()
    worker.wake()
    return ok("suno_approve_task", job_summary(job))


async def resume_task(job_service: JobService, worker, job_id: str) -> dict:
    try:
        job = _load(job_service, job_id)
        if job.state != JobState.USER_ACTION_REQUIRED or job.resume_state is None:
            raise InvalidStateTransitionError(
                f"{job_id}: 사용자 개입 대기 상태가 아님 ({job.state.value})"
            )
        job_service.transition(job, JobState(job.resume_state))
    except SunoBrowserError as exc:
        return fail("suno_resume_task", exc)
    worker.ensure_started()
    worker.wake()
    return ok("suno_resume_task", job_summary(job))


def register(mcp, job_service: JobService, settings: Settings, worker) -> None:
    @mcp.tool()
    async def suno_generate_music(
        prompt: str,
        instrumental: bool = False,
        require_approval: bool | None = None,
    ) -> dict:
        """Suno Simple 모드 음악 생성 Job을 등록한다."""
        return await generate_music(
            job_service, settings, worker, prompt, instrumental, require_approval
        )

    @mcp.tool()
    async def suno_generate_custom_music(
        title: str,
        lyrics: str,
        style: str,
        instrumental: bool = False,
        require_approval: bool | None = None,
    ) -> dict:
        """제목·가사·스타일을 지정한 Custom 생성 Job을 등록한다."""
        return await generate_custom_music(
            job_service, settings, worker,
            title, lyrics, style, instrumental, require_approval,
        )

    @mcp.tool()
    async def suno_approve_task(job_id: str) -> dict:
        """승인 대기 Job을 승인해 제출을 진행시킨다."""
        return await approve_task(job_service, worker, job_id)

    @mcp.tool()
    async def suno_resume_task(job_id: str) -> dict:
        """사용자 개입(로그인·CAPTCHA) 완료 후 Job을 중단 지점부터 재개한다."""
        return await resume_task(job_service, worker, job_id)
```

`core/server.py`를 다음으로 교체:

```python
"""FastMCP 서버 조립. stdout은 MCP 프로토콜 전용이다."""

from mcp.server.fastmcp import FastMCP

from application.session_service import SessionService
from core.config import Settings
from tools import audio_tools, info_tools, session_tools, task_tools


def build_server(
    settings: Settings, sessions: SessionService | None = None
) -> FastMCP:
    mcp = FastMCP("suno-browser-agent")
    if sessions is not None:
        session_tools.register(mcp, sessions)
        info_tools.register(mcp, sessions)
        return mcp

    from application.app_context import AppContext
    from application.worker import JobWorker

    ctx = AppContext.build(settings)
    worker = JobWorker(ctx)
    session_tools.register(mcp, ctx.sessions)
    info_tools.register(mcp, ctx.sessions)
    task_tools.register(mcp, ctx.job_service)
    audio_tools.register(mcp, ctx.job_service, ctx.settings, worker)
    return mcp
```

`tests/unit/test_server.py`의 등록 단언 테스트에서 `build_server(_settings(tmp_path))` 경로(기본 조립)의 names 단언에 추가:

```python
    for name in (
        "suno_generate_music", "suno_generate_custom_music",
        "suno_approve_task", "suno_resume_task",
        "suno_get_task", "suno_list_tasks", "suno_cancel_task",
    ):
        assert name in names
```

(주의: 기존 테스트가 NullSessionService 주입 경로로 도구 목록을 검증한다면 그 경로는 session/info 2종만 등록된다 — 기본 조립 경로로 새 단언을 작성하라. 워커는 `ensure_started`가 도구 호출 시점에만 불리므로 조립만으로는 미기동.)

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_audio_tools.py tests/unit/test_server.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-7-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-7-full.txt"`

```powershell
git add suno-browser-agent/tools/audio_tools.py suno-browser-agent/core/server.py suno-browser-agent/tests/unit/test_audio_tools.py suno-browser-agent/tests/unit/test_server.py
git commit -m "feat(sp-a): 생성·승인·재개 도구와 서버 배선 추가"
```

---

### Task 8: 하위 호환 정리와 마무리 검증

**Files:**
- Modify: `suno-browser-agent/persistence/repositories.py` (create/save/append_event 처리 결정 반영)
- Modify: `suno-browser-agent/application/state_machine.py` (분기 병합)
- Modify: 테스트 파일들 (아래 결정에 따라)
- Test: 기존 스위트 전체

**결정 사항(스펙 오너):**
- `append_event`·`save`는 테스트·도구(approve의 `repo.save`)가 사용 중이므로 **유지**한다. `create`는 프로덕션 소비자가 없으므로 **제거**하고, 이를 사용하던 테스트(`test_repositories.py`의 create/get 왕복 등)는 `create_with_event`로 교체한다.
- `state_machine.can_transition`의 PAUSED/FAILED 분기를 `if new in (S.PAUSED, S.FAILED): return old not in (S.DRAFT, S.PAUSED)`로 병합한다(동작 불변 — 기존 테스트가 증명).

- [ ] **Step 1: RED — create 제거 전 사용처 교체 테스트 확인**

`tests/unit/test_repositories.py`에서 `repo.create(job)` 호출을 전부 `repo.create_with_event(job)`로 교체하고, `test_events_sequence_is_append_only`는 created 이벤트 1개가 이미 존재하므로 기대 sequence를 `[1, 2, 3]`(created + 수동 2개)으로 수정한다. 그 후 `persistence/repositories.py`에서 `create` 메서드를 삭제한다.

Run (삭제 전 교체만 반영한 상태): `python -m pytest tests/unit/test_repositories.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-8-red.txt"`
Expected: 교체 직후 `test_events_sequence_is_append_only`가 기존 기대값으로 FAIL → 기대값 수정 후 통과 (이 과정을 캡처에 남겨라 — 이 태스크의 RED는 "교체가 실제로 동작을 바꿈"의 증거다)

- [ ] **Step 2: 구현 — create 삭제·분기 병합**

`persistence/repositories.py`: `create()` 삭제. `application/state_machine.py`:

```python
    if new in (S.PAUSED, S.FAILED):
        return old not in (S.DRAFT, S.PAUSED)
```

(기존 두 분기 대체. docstring 불변.)

- [ ] **Step 3: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_repositories.py tests/unit/test_state_machine.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-8-green.txt"`

- [ ] **Step 4: 전체 스위트 + grep 검증**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p5-task-8-full.txt"`
그리고 `repo.create(` 잔존 호출이 없음을 grep으로 확인해 리포트에 기록.

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/persistence/repositories.py suno-browser-agent/application/state_machine.py suno-browser-agent/tests/unit/test_repositories.py
git commit -m "refactor(sp-a): 미사용 저장 경로 제거와 분기 정리"
```

---

## Plan 5 완료 기준

- [ ] `python -m pytest -q` 전체 통과 (browser 마커만 skipped)
- [ ] `python -m pytest -m contract -q` — worker_flow 3종 포함 통과 (실제 화면 입력·1회 클릭 검증)
- [ ] MCP 도구 10종 등록: session 2 + info 1 + task 3 + audio 4 (+ Plan 2의 open_browser 포함 재계산: get_session_status, open_browser, list_capabilities, get/list/cancel, generate/custom/approve/resume)
- [ ] Create 클릭 계약(SUBMITTING 선커밋 → ensure_can_submit → mark → 1회 클릭)이 contract 테스트로 고정
- [ ] 커밋 8개, TDD 아티팩트 `.superpowers/sdd/p5-task-*.txt` 존재

## 스펙 커버리지 (Plan 5 기준)

| 스펙 요구 | 커버 |
|---|---|
| §5 생성 흐름(로그인 확인→입력→승인→SUBMITTING 선커밋→1회 클릭→WAITING) | Task 5, 6 |
| §6 도구: generate/custom/approve/resume/get/list/cancel | Task 4, 7 |
| §3.1 작업 큐·동시 1개·승인 기본 켜짐 | Task 5, 7 (settings.require_approval_before_create) |
| Plan 4 이관 8건 | Task 1, 2, 3, 6, 7, 8 (지도 참조) |
| 나머지 (결과 감시·다운로드·Manifest → Plan 6, 복구·알림·패키징·E2E → Plan 7) | 후속 계획 |
