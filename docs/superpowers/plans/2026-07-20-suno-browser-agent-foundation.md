# SP-A MySuno Browser Agent — Plan 1/5: 기반 구축 (Foundation)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** SP-A의 도메인 코어(Job 상태 머신·SQLite 영속성·Locator Catalog·공통 Envelope)와 동작하는 stdio MCP 서버 스켈레톤(`suno_get_session_status`)을 TDD로 구축한다.

**Architecture:** 단일 프로세스 로컬 앱. `tools → application → browser·persistence` 단방향 계층. 상태 전환은 `JobService.transition()` 한 곳에서만 수행하고 모든 전환을 `job_events`에 append-only 기록한다. 이 계획에서는 Playwright를 아직 사용하지 않는다(브라우저 계층은 Plan 2).

**Tech Stack:** Python 3.12+, `mcp`(FastMCP), Pydantic 2, SQLite(표준 라이브러리 `sqlite3`), pytest + pytest-asyncio

**Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`

## 계획 시리즈 (본 문서는 Plan 1)

| 계획 | 범위 | 스펙 매핑 |
|---|---|---|
| **Plan 1 (본 문서)** | 부트스트랩, 예외·Envelope, Job 상태 머신, SQLite, JobService, Locator Catalog 파서, 설정, MCP 서버 스켈레톤, CLI·doctor | 스펙 §4, §5(상태 규칙), §6(Envelope·1개 도구), §7(예외), §8, §9(Unit) |
| Plan 2 | Playwright Persistent Context, Profile Lock, 로그인 감지, USER_ACTION_REQUIRED, Capability 탐지, Contract Fixture | 스펙 §3.1(계정·브라우저), §7(사용자 개입), §9(Contract) |
| Plan 3 | Simple/Custom Generate Workflow, 승인(`suno_approve_task`), Idempotency Guard | 스펙 §5(생성 흐름), §3.1(음악 생성) |
| Plan 4 | 결과 카드 기준점 탐지, 다운로드, SHA-256, Manifest, 부분 실패 | 스펙 §5(결과·다운로드), §8(Manifest) |
| Plan 5 | 나머지 MCP 도구 전체, 토스트 알림, 재시작 복구, doctor 완성, 패키징, 실제 Suno 수동 E2E | 스펙 §6(10종), §3.1(작업 관리), §13 |

각 계획은 독립적으로 테스트 가능한 동작 소프트웨어를 산출한다. Plan N 완료 후 Plan N+1을 작성한다.

## Global Constraints

- Python **3.12 이상**. 프로덕션 의존성은 `mcp>=1.2`, `pydantic>=2.7` **만** 허용(브레인스토밍에서 승인된 스택). dev 의존성: `pytest>=8.0`, `pytest-asyncio>=0.23`. 추가 프로덕션 의존성은 사용자 승인 필요(AGENTS.md).
- 모든 명령은 **`suno-browser-agent/` 디렉터리에서** 실행한다(레포 루트 기준 `D:\sources\github\MOODORA-Agent\suno-browser-agent`).
- stdout 순수성: `mcp` 명령 실행 경로에서 stdout에 MCP 프로토콜 외 출력 금지. 로깅은 stderr + 파일만(스펙 §6).
- 로그·예외 메시지에 비밀번호·Cookie·토큰을 절대 기록하지 않는다(스펙 §11).
- 커밋 메시지: `.gitmessage.txt` 규칙 — `<type>(<scope>): 한글 제목`(50자 이내, 현재형, 마침표 없음). type은 소문자 영문 키워드(feat/fix/test/chore/docs 등).
- TDD: 각 태스크는 RED(실패 테스트) → GREEN(최소 구현) 순서를 지키고 태스크마다 커밋한다.
- Windows(PowerShell) 기준. 경로 구분자는 Python `pathlib`로 처리한다.
- 계층 규칙: `tools`는 Playwright·DB 직접 접근 금지, `persistence`는 도메인 규칙 결정 금지, 상태 전환은 `JobService.transition()` 한 곳.

---

### Task 1: 프로젝트 부트스트랩

**Files:**
- Create: `suno-browser-agent/pyproject.toml`
- Create: `suno-browser-agent/conftest.py`
- Create: `suno-browser-agent/.gitignore`
- Create: `suno-browser-agent/README.md`
- Create: `suno-browser-agent/LICENSES/THIRD_PARTY_NOTICES.md`
- Create: `suno-browser-agent/core/__init__.py`, `application/__init__.py`, `browser/__init__.py`, `persistence/__init__.py`, `tools/__init__.py`
- Test: `suno-browser-agent/tests/unit/test_smoke.py`

**Interfaces:**
- Consumes: 없음 (첫 태스크)
- Produces: `core.__version__: str = "0.1.0"`, 패키지 임포트 경로(`core`, `application`, `browser`, `persistence`, `tools`), pytest 실행 환경

- [ ] **Step 1: 실패하는 스모크 테스트 작성**

`tests/unit/test_smoke.py`:

```python
from core import __version__


def test_version():
    assert __version__ == "0.1.0"


def test_packages_importable():
    import application
    import browser
    import persistence
    import tools

    assert all([application, browser, persistence, tools])
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_smoke.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core'` (pytest 자체가 없으면 Step 3의 설치 후 다시 실행해 실패를 확인한다)

- [ ] **Step 3: 프로젝트 뼈대 작성**

`pyproject.toml`:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "suno-browser-agent"
version = "0.1.0"
description = "Suno web UI browser automation agent with a local MCP server"
requires-python = ">=3.12"
dependencies = [
  "mcp>=1.2",
  "pydantic>=2.7",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.0",
  "pytest-asyncio>=0.23",
]

[tool.hatch.build.targets.wheel]
packages = ["core", "application", "browser", "persistence", "tools"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

`conftest.py` (루트 — 테스트가 로컬 패키지를 임포트하도록 보장):

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
```

`.gitignore`:

```text
__pycache__/
*.egg-info/
.pytest_cache/
.venv/
```

`core/__init__.py`:

```python
__version__ = "0.1.0"
```

`application/__init__.py`, `browser/__init__.py`, `persistence/__init__.py`, `tools/__init__.py`: 빈 파일로 생성.

`README.md`:

```markdown
# MySuno Browser Agent (SP-A)

사용자 본인의 Suno 계정을 표시형(Headed) 브라우저로 조작하여 음악 생성을
자동화하는 Windows 로컬 프로그램. 로컬 stdio MCP 서버를 제공한다.

> This project is an independent browser automation tool and is not
> affiliated with or endorsed by Suno or AceDataCloud.

- 사용자는 본인 계정과 본인 구독만 사용해야 한다.
- CAPTCHA 자동 우회·브라우저 지문 위장 기능은 포함하지 않는다.

설계 문서: `../docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`
```

`LICENSES/THIRD_PARTY_NOTICES.md`:

```markdown
# Third Party Notices

## AceDataCloud/SunoMCP

본 프로젝트는 https://github.com/AceDataCloud/SunoMCP 의 계층 구조
(core/tools 분리, 도구 모듈 구성)를 벤치마킹했다. 코드는 새로 작성했으며,
향후 해당 저장소의 코드를 복사·파생할 경우 아래 MIT 라이선스 고지를
보존해야 한다.

MIT License

Copyright (c) AceDataCloud

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

의존성 설치(최초 1회, 네트워크 필요):

Run: `python -m pip install -e ".[dev]"`

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_smoke.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent
git commit -m "chore(sp-a): 프로젝트 뼈대와 스모크 테스트 추가"
```

---

### Task 2: 공통 예외 계층과 오류 코드

**Files:**
- Create: `suno-browser-agent/core/exceptions.py`
- Test: `suno-browser-agent/tests/unit/test_exceptions.py`

**Interfaces:**
- Consumes: 없음
- Produces: `SunoBrowserError`(base, 속성 `code: str` — UPPER_SNAKE, `user_actionable: bool`)와 하위 예외 18종. 이후 모든 태스크가 이 예외를 사용한다. 특히 `ConfigurationError`, `PersistenceError`, `LocatorNotFoundError`, `SubmitStateUnknownError`, `InvalidStateTransitionError`, `CaptchaRequiredError`.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_exceptions.py`:

```python
from core.exceptions import (
    CaptchaRequiredError,
    InvalidStateTransitionError,
    LoginRequiredError,
    PersistenceError,
    SubmitStateUnknownError,
    SunoBrowserError,
)


def test_code_is_upper_snake_of_class_name():
    assert CaptchaRequiredError().code == "CAPTCHA_REQUIRED"
    assert SubmitStateUnknownError().code == "SUBMIT_STATE_UNKNOWN"
    assert InvalidStateTransitionError().code == "INVALID_STATE_TRANSITION"
    assert PersistenceError().code == "PERSISTENCE"


def test_user_actionable_flags():
    assert CaptchaRequiredError().user_actionable is True
    assert LoginRequiredError().user_actionable is True
    assert SubmitStateUnknownError().user_actionable is True
    assert PersistenceError().user_actionable is False


def test_all_inherit_base():
    assert issubclass(CaptchaRequiredError, SunoBrowserError)
    assert issubclass(PersistenceError, SunoBrowserError)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_exceptions.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.exceptions'`

- [ ] **Step 3: 최소 구현**

`core/exceptions.py`:

```python
"""SP-A 공통 예외 계층 (스펙 §7, 2차 요구사항 §20).

오류 코드는 클래스명에서 자동 파생한다: CaptchaRequiredError -> CAPTCHA_REQUIRED.
user_actionable=True는 사용자가 브라우저에서 직접 조치하여 복구할 수 있음을 뜻한다.
"""

import re


class SunoBrowserError(Exception):
    user_actionable = False

    @property
    def code(self) -> str:
        name = type(self).__name__.removesuffix("Error")
        return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


class ConfigurationError(SunoBrowserError):
    pass


class BrowserLaunchError(SunoBrowserError):
    pass


class BrowserProfileLockedError(SunoBrowserError):
    pass


class NavigationError(SunoBrowserError):
    pass


class LoginRequiredError(SunoBrowserError):
    user_actionable = True


class CaptchaRequiredError(SunoBrowserError):
    user_actionable = True


class UserApprovalRequiredError(SunoBrowserError):
    user_actionable = True


class LocatorNotFoundError(SunoBrowserError):
    pass


class LocatorAmbiguousError(SunoBrowserError):
    pass


class UnsupportedCapabilityError(SunoBrowserError):
    pass


class InputValidationError(SunoBrowserError):
    pass


class SubmitStateUnknownError(SunoBrowserError):
    user_actionable = True


class GenerationTimeoutError(SunoBrowserError):
    pass


class ResultDetectionError(SunoBrowserError):
    pass


class DownloadError(SunoBrowserError):
    pass


class CredentialStoreError(SunoBrowserError):
    pass


class PersistenceError(SunoBrowserError):
    pass


class InvalidStateTransitionError(SunoBrowserError):
    pass
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_exceptions.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/core/exceptions.py suno-browser-agent/tests/unit/test_exceptions.py
git commit -m "feat(sp-a): 공통 예외 계층과 오류 코드 추가"
```

---

### Task 3: MCP 공통 결과 Envelope

**Files:**
- Create: `suno-browser-agent/core/result.py`
- Test: `suno-browser-agent/tests/unit/test_result.py`

**Interfaces:**
- Consumes: `core.exceptions.SunoBrowserError`
- Produces: `ErrorInfo(code, message)`, `UserAction(type, resume_tool)`, `Envelope`, 함수 `ok(tool: str, data: dict | None = None) -> dict`, `fail(tool: str, exc: SunoBrowserError, data: dict | None = None, user_action: UserAction | None = None) -> dict`. 모든 MCP 도구는 이 두 함수로만 응답을 만든다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_result.py`:

```python
from core.exceptions import CaptchaRequiredError
from core.result import UserAction, fail, ok


def test_ok_envelope_shape():
    body = ok("suno_get_task", {"job_id": "job_x"})
    assert body == {
        "success": True,
        "tool": "suno_get_task",
        "data": {"job_id": "job_x"},
        "error": None,
        "requires_user_action": False,
        "user_action": None,
    }


def test_ok_defaults_to_empty_data():
    assert ok("suno_list_tasks")["data"] == {}


def test_fail_envelope_with_user_action():
    body = fail(
        "suno_generate_music",
        CaptchaRequiredError("Complete the verification in the opened Suno browser."),
        data={"job_id": "job_x"},
        user_action=UserAction(type="captcha", resume_tool="suno_resume_task"),
    )
    assert body["success"] is False
    assert body["error"] == {
        "code": "CAPTCHA_REQUIRED",
        "message": "Complete the verification in the opened Suno browser.",
    }
    assert body["requires_user_action"] is True
    assert body["user_action"] == {"type": "captcha", "resume_tool": "suno_resume_task"}
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_result.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.result'`

- [ ] **Step 3: 최소 구현**

`core/result.py`:

```python
"""MCP 공통 응답 Envelope (스펙 §6, 2차 요구사항 §17.2)."""

from typing import Any

from pydantic import BaseModel

from core.exceptions import SunoBrowserError


class ErrorInfo(BaseModel):
    code: str
    message: str


class UserAction(BaseModel):
    type: str  # "captcha" | "login" | "terms" | "approval" | "unknown_dialog"
    resume_tool: str


class Envelope(BaseModel):
    success: bool
    tool: str
    data: dict[str, Any] = {}
    error: ErrorInfo | None = None
    requires_user_action: bool = False
    user_action: UserAction | None = None


def ok(tool: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return Envelope(success=True, tool=tool, data=data or {}).model_dump()


def fail(
    tool: str,
    exc: SunoBrowserError,
    data: dict[str, Any] | None = None,
    user_action: UserAction | None = None,
) -> dict[str, Any]:
    return Envelope(
        success=False,
        tool=tool,
        data=data or {},
        error=ErrorInfo(code=exc.code, message=str(exc)),
        requires_user_action=exc.user_actionable or user_action is not None,
        user_action=user_action,
    ).model_dump()
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_result.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/core/result.py suno-browser-agent/tests/unit/test_result.py
git commit -m "feat(sp-a): MCP 공통 결과 Envelope 추가"
```

---

### Task 4: Job 상태 Enum과 상태 머신

**Files:**
- Create: `suno-browser-agent/core/types.py`
- Create: `suno-browser-agent/application/state_machine.py`
- Test: `suno-browser-agent/tests/unit/test_state_machine.py`

**Interfaces:**
- Consumes: `core.exceptions.InvalidStateTransitionError`
- Produces: `JobState(StrEnum)` 16개 상태, `JobType(StrEnum)`(`GENERATE="generate"`, `CUSTOM_GENERATE="custom_generate"`), `can_transition(old: JobState, new: JobState) -> bool`, `ensure_transition(old, new) -> None`(불허 시 `InvalidStateTransitionError`), 상수 `TERMINAL_STATES: frozenset[JobState]`, `RESUMABLE_STATES: frozenset[JobState]`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_state_machine.py`:

```python
import pytest

from application.state_machine import can_transition, ensure_transition
from core.exceptions import InvalidStateTransitionError
from core.types import JobState as S


def test_happy_path_transitions_are_allowed():
    order = [
        S.DRAFT, S.QUEUED, S.STARTING_BROWSER, S.CHECKING_LOGIN, S.NAVIGATING,
        S.FILLING_FORM, S.AWAITING_APPROVAL, S.SUBMITTING,
        S.WAITING_FOR_GENERATION, S.RESULT_DETECTED, S.DOWNLOADING, S.COMPLETED,
    ]
    for old, new in zip(order, order[1:]):
        ensure_transition(old, new)


def test_approval_can_be_skipped():
    assert can_transition(S.FILLING_FORM, S.SUBMITTING)


def test_terminal_states_have_no_exit():
    for terminal in (S.COMPLETED, S.CANCELLED, S.FAILED):
        assert not can_transition(terminal, S.QUEUED)
        assert not can_transition(terminal, S.FAILED)


def test_user_action_required_resumes_only_to_pipeline():
    assert can_transition(S.USER_ACTION_REQUIRED, S.SUBMITTING)
    assert can_transition(S.USER_ACTION_REQUIRED, S.CHECKING_LOGIN)
    assert not can_transition(S.USER_ACTION_REQUIRED, S.COMPLETED)


def test_any_active_state_can_pause_cancel_fail():
    assert can_transition(S.FILLING_FORM, S.FAILED)
    assert can_transition(S.QUEUED, S.CANCELLED)
    assert can_transition(S.WAITING_FOR_GENERATION, S.PAUSED)


def test_skipping_pipeline_stage_is_rejected():
    assert not can_transition(S.QUEUED, S.SUBMITTING)
    with pytest.raises(InvalidStateTransitionError):
        ensure_transition(S.QUEUED, S.SUBMITTING)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_state_machine.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.types'`

- [ ] **Step 3: 최소 구현**

`core/types.py`:

```python
"""Job 도메인 Enum (스펙 §5, 2차 요구사항 §12.1)."""

from enum import StrEnum


class JobState(StrEnum):
    DRAFT = "draft"
    QUEUED = "queued"
    STARTING_BROWSER = "starting_browser"
    CHECKING_LOGIN = "checking_login"
    USER_ACTION_REQUIRED = "user_action_required"
    NAVIGATING = "navigating"
    FILLING_FORM = "filling_form"
    AWAITING_APPROVAL = "awaiting_approval"
    SUBMITTING = "submitting"
    WAITING_FOR_GENERATION = "waiting_for_generation"
    RESULT_DETECTED = "result_detected"
    DOWNLOADING = "downloading"
    COMPLETED = "completed"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"


class JobType(StrEnum):
    GENERATE = "generate"
    CUSTOM_GENERATE = "custom_generate"
```

`application/state_machine.py`:

```python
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
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_state_machine.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/core/types.py suno-browser-agent/application/state_machine.py suno-browser-agent/tests/unit/test_state_machine.py
git commit -m "feat(sp-a): Job 상태 Enum과 상태 머신 추가"
```

---

### Task 5: Job 모델과 SQLite 저장소·이벤트 로그

**Files:**
- Create: `suno-browser-agent/persistence/models.py`
- Create: `suno-browser-agent/persistence/database.py`
- Create: `suno-browser-agent/persistence/repositories.py`
- Test: `suno-browser-agent/tests/unit/test_repositories.py`

**Interfaces:**
- Consumes: `core.types.JobState/JobType`, `core.exceptions.PersistenceError`
- Produces:
  - `Job` dataclass(2차 요구사항 §12.2의 전체 필드) + `Job.new(job_type: JobType, request: dict, approval_required: bool, app_version: str, catalog_version: str) -> Job`
  - `connect(db_path: Path) -> sqlite3.Connection` (스키마 자동 생성, WAL)
  - `JobRepository(conn)`: `create(job)`, `get(job_id) -> Job | None`, `save(job)`, `list_jobs(state: JobState | None = None, limit: int = 20) -> list[Job]`, `append_event(job_id, event_type, old_state, new_state, payload: dict | None = None)`, `events(job_id) -> list[dict]`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_repositories.py`:

```python
import pytest

from core.types import JobState, JobType
from persistence.database import connect
from persistence.models import Job
from persistence.repositories import JobRepository


@pytest.fixture
def repo(tmp_path):
    conn = connect(tmp_path / "db" / "agent.sqlite3")
    yield JobRepository(conn)
    conn.close()


def make_job() -> Job:
    return Job.new(
        JobType.GENERATE,
        {"prompt": "rainy night jazz", "instrumental": True},
        approval_required=True,
        app_version="0.1.0",
        catalog_version="2026.07.1",
    )


def test_new_job_defaults():
    job = make_job()
    assert job.id.startswith("job_")
    assert job.state == JobState.DRAFT
    assert job.submit_confirmed is False
    assert '"prompt"' in job.request_json


def test_create_and_get_roundtrip(repo):
    job = make_job()
    repo.create(job)
    loaded = repo.get(job.id)
    assert loaded is not None
    assert loaded.id == job.id
    assert loaded.type == JobType.GENERATE
    assert loaded.state == JobState.DRAFT
    assert loaded.request_json == job.request_json
    assert loaded.approval_required is True


def test_get_missing_returns_none(repo):
    assert repo.get("job_missing") is None


def test_save_updates_state(repo):
    job = make_job()
    repo.create(job)
    job.state = JobState.QUEUED
    repo.save(job)
    assert repo.get(job.id).state == JobState.QUEUED


def test_events_sequence_is_append_only(repo):
    job = make_job()
    repo.create(job)
    repo.append_event(job.id, "created", None, JobState.DRAFT)
    repo.append_event(job.id, "state_changed", JobState.DRAFT, JobState.QUEUED)
    events = repo.events(job.id)
    assert [e["sequence"] for e in events] == [1, 2]
    assert events[1]["old_state"] == "draft"
    assert events[1]["new_state"] == "queued"


def test_list_jobs_filters_by_state(repo):
    a, b = make_job(), make_job()
    repo.create(a)
    repo.create(b)
    b.state = JobState.QUEUED
    repo.save(b)
    queued = repo.list_jobs(state=JobState.QUEUED)
    assert [j.id for j in queued] == [b.id]
    assert len(repo.list_jobs()) == 2
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_repositories.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'persistence.database'`

- [ ] **Step 3: 최소 구현**

`persistence/models.py`:

```python
"""Job 영속 모델 (2차 요구사항 §12.2)."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from core.types import JobState, JobType


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    type: JobType
    state: JobState
    request_json: str
    created_at: str
    updated_at: str
    started_at: str | None = None
    completed_at: str | None = None
    current_step: str | None = None
    requires_user_action: bool = False
    user_action_reason: str | None = None
    approval_required: bool = True
    approved_at: str | None = None
    submit_attempted_at: str | None = None
    submit_confirmed: bool = False
    baseline_snapshot_json: str | None = None
    result_json: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    app_version: str = ""
    locator_catalog_version: str = ""

    @classmethod
    def new(
        cls,
        job_type: JobType,
        request: dict,
        approval_required: bool,
        app_version: str,
        catalog_version: str,
    ) -> "Job":
        now = utcnow()
        return cls(
            id=f"job_{uuid4().hex}",
            type=job_type,
            state=JobState.DRAFT,
            request_json=json.dumps(request, ensure_ascii=False),
            created_at=now,
            updated_at=now,
            approval_required=approval_required,
            app_version=app_version,
            locator_catalog_version=catalog_version,
        )
```

`persistence/database.py`:

```python
"""SQLite 연결과 스키마 (스펙 §8)."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  type TEXT NOT NULL,
  state TEXT NOT NULL,
  request_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  started_at TEXT,
  completed_at TEXT,
  current_step TEXT,
  requires_user_action INTEGER NOT NULL DEFAULT 0,
  user_action_reason TEXT,
  approval_required INTEGER NOT NULL DEFAULT 1,
  approved_at TEXT,
  submit_attempted_at TEXT,
  submit_confirmed INTEGER NOT NULL DEFAULT 0,
  baseline_snapshot_json TEXT,
  result_json TEXT,
  error_code TEXT,
  error_message TEXT,
  retry_count INTEGER NOT NULL DEFAULT 0,
  app_version TEXT NOT NULL DEFAULT '',
  locator_catalog_version TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS job_events (
  job_id TEXT NOT NULL,
  sequence INTEGER NOT NULL,
  occurred_at TEXT NOT NULL,
  event_type TEXT NOT NULL,
  old_state TEXT,
  new_state TEXT,
  payload_json TEXT,
  PRIMARY KEY (job_id, sequence)
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn
```

`persistence/repositories.py`:

```python
"""Job 저장소. 도메인 규칙(전환 검증 등)은 JobService가 담당한다."""

import json
import sqlite3
from dataclasses import asdict, fields

from core.exceptions import PersistenceError
from core.types import JobState, JobType
from persistence.models import Job, utcnow

_JOB_COLUMNS = [f.name for f in fields(Job)]


class JobRepository:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def create(self, job: Job) -> None:
        cols = ", ".join(_JOB_COLUMNS)
        marks = ", ".join("?" for _ in _JOB_COLUMNS)
        try:
            with self._conn:
                self._conn.execute(
                    f"INSERT INTO jobs ({cols}) VALUES ({marks})",
                    self._to_row(job),
                )
        except sqlite3.Error as e:
            raise PersistenceError(f"job insert 실패: {e}") from e

    def get(self, job_id: str) -> Job | None:
        row = self._conn.execute(
            "SELECT * FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        return self._to_job(row) if row else None

    def save(self, job: Job) -> None:
        job.updated_at = utcnow()
        assigns = ", ".join(f"{c} = ?" for c in _JOB_COLUMNS if c != "id")
        values = [v for c, v in zip(_JOB_COLUMNS, self._to_row(job)) if c != "id"]
        try:
            with self._conn:
                self._conn.execute(
                    f"UPDATE jobs SET {assigns} WHERE id = ?", (*values, job.id)
                )
        except sqlite3.Error as e:
            raise PersistenceError(f"job update 실패: {e}") from e

    def list_jobs(
        self, state: JobState | None = None, limit: int = 20
    ) -> list[Job]:
        if state is None:
            rows = self._conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM jobs WHERE state = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (state.value, limit),
            ).fetchall()
        return [self._to_job(r) for r in rows]

    def append_event(
        self,
        job_id: str,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None = None,
    ) -> None:
        try:
            with self._conn:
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
        except sqlite3.Error as e:
            raise PersistenceError(f"event insert 실패: {e}") from e

    def events(self, job_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM job_events WHERE job_id = ? ORDER BY sequence",
            (job_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _to_row(job: Job) -> tuple:
        d = asdict(job)
        d["type"] = job.type.value
        d["state"] = job.state.value
        d["requires_user_action"] = int(job.requires_user_action)
        d["approval_required"] = int(job.approval_required)
        d["submit_confirmed"] = int(job.submit_confirmed)
        return tuple(d[c] for c in _JOB_COLUMNS)

    @staticmethod
    def _to_job(row: sqlite3.Row) -> Job:
        d = dict(row)
        d["type"] = JobType(d["type"])
        d["state"] = JobState(d["state"])
        d["requires_user_action"] = bool(d["requires_user_action"])
        d["approval_required"] = bool(d["approval_required"])
        d["submit_confirmed"] = bool(d["submit_confirmed"])
        return Job(**d)
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_repositories.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/persistence suno-browser-agent/tests/unit/test_repositories.py
git commit -m "feat(sp-a): Job 모델과 SQLite 저장소 추가"
```

---

### Task 6: JobService — 상태 전환 단일 지점과 제출 가드

**Files:**
- Create: `suno-browser-agent/application/job_service.py`
- Test: `suno-browser-agent/tests/unit/test_job_service.py`

**Interfaces:**
- Consumes: `JobRepository`, `Job`, `ensure_transition`, `utcnow`, 예외(`SubmitStateUnknownError`, `InvalidStateTransitionError`)
- Produces: `JobService(repo, app_version: str, catalog_version: str)`:
  - `create_job(job_type: JobType, request: dict, approval_required: bool = True) -> Job` — DRAFT 생성 후 즉시 QUEUED 전환·이벤트 기록
  - `transition(job: Job, new_state: JobState, current_step: str | None = None, reason: str | None = None, error: SunoBrowserError | None = None) -> Job`
  - `mark_submit_attempted(job) -> Job`, `confirm_submit(job) -> Job`, `ensure_can_submit(job) -> None`
  - Plan 2~5의 Workflow·MCP 도구는 전부 이 서비스로만 상태를 바꾼다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_job_service.py`:

```python
import pytest

from application.job_service import JobService
from core.exceptions import (
    CaptchaRequiredError,
    InvalidStateTransitionError,
    SubmitStateUnknownError,
)
from core.types import JobState, JobType
from persistence.database import connect
from persistence.repositories import JobRepository


@pytest.fixture
def service(tmp_path):
    conn = connect(tmp_path / "agent.sqlite3")
    yield JobService(
        JobRepository(conn), app_version="0.1.0", catalog_version="2026.07.1"
    )
    conn.close()


def test_create_job_lands_in_queued_with_events(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "city pop"})
    assert job.state == JobState.QUEUED
    events = service.repo.events(job.id)
    assert [e["event_type"] for e in events] == ["created", "state_changed"]


def test_invalid_transition_raises_and_keeps_state(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    with pytest.raises(InvalidStateTransitionError):
        service.transition(job, JobState.SUBMITTING)
    assert service.repo.get(job.id).state == JobState.QUEUED


def test_user_action_required_records_reason(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.transition(job, JobState.STARTING_BROWSER)
    service.transition(job, JobState.CHECKING_LOGIN)
    service.transition(
        job,
        JobState.USER_ACTION_REQUIRED,
        reason="captcha",
        error=CaptchaRequiredError("verify"),
    )
    loaded = service.repo.get(job.id)
    assert loaded.requires_user_action is True
    assert loaded.user_action_reason == "captcha"
    assert loaded.error_code == "CAPTCHA_REQUIRED"


def test_submit_guard_blocks_unconfirmed_second_attempt(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.ensure_can_submit(job)  # 최초에는 통과
    service.mark_submit_attempted(job)
    with pytest.raises(SubmitStateUnknownError):
        service.ensure_can_submit(job)


def test_confirmed_submit_cannot_resubmit(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    service.mark_submit_attempted(job)
    service.confirm_submit(job)
    with pytest.raises(InvalidStateTransitionError):
        service.ensure_can_submit(job)


def test_completed_sets_completed_at(service):
    job = service.create_job(JobType.GENERATE, {"prompt": "x"})
    for state in (
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING, JobState.COMPLETED,
    ):
        service.transition(job, state)
    assert service.repo.get(job.id).completed_at is not None
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_job_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'application.job_service'`

- [ ] **Step 3: 최소 구현**

`application/job_service.py`:

```python
"""Job 생명주기 서비스. 상태 전환은 이 클래스의 transition()에서만 수행한다."""

from application.state_machine import ensure_transition
from core.exceptions import (
    InvalidStateTransitionError,
    SubmitStateUnknownError,
    SunoBrowserError,
)
from core.types import JobState, JobType
from persistence.models import Job, utcnow
from persistence.repositories import JobRepository


class JobService:
    def __init__(self, repo: JobRepository, app_version: str, catalog_version: str):
        self.repo = repo
        self._app_version = app_version
        self._catalog_version = catalog_version

    def create_job(
        self,
        job_type: JobType,
        request: dict,
        approval_required: bool = True,
    ) -> Job:
        job = Job.new(
            job_type,
            request,
            approval_required=approval_required,
            app_version=self._app_version,
            catalog_version=self._catalog_version,
        )
        self.repo.create(job)
        self.repo.append_event(job.id, "created", None, JobState.DRAFT)
        return self.transition(job, JobState.QUEUED)

    def transition(
        self,
        job: Job,
        new_state: JobState,
        current_step: str | None = None,
        reason: str | None = None,
        error: SunoBrowserError | None = None,
    ) -> Job:
        ensure_transition(job.state, new_state)
        old_state = job.state
        job.state = new_state
        job.current_step = current_step or job.current_step
        job.requires_user_action = new_state == JobState.USER_ACTION_REQUIRED
        job.user_action_reason = reason if job.requires_user_action else None
        if error is not None:
            job.error_code = error.code
            job.error_message = str(error)
        if new_state == JobState.STARTING_BROWSER and job.started_at is None:
            job.started_at = utcnow()
        if new_state == JobState.COMPLETED:
            job.completed_at = utcnow()
        self.repo.save(job)
        self.repo.append_event(
            job.id, "state_changed", old_state, new_state,
            {"reason": reason} if reason else None,
        )
        return job

    def mark_submit_attempted(self, job: Job) -> Job:
        job.submit_attempted_at = utcnow()
        self.repo.save(job)
        self.repo.append_event(job.id, "submit_attempted", job.state, job.state)
        return job

    def confirm_submit(self, job: Job) -> Job:
        job.submit_confirmed = True
        self.repo.save(job)
        self.repo.append_event(job.id, "submit_confirmed", job.state, job.state)
        return job

    def ensure_can_submit(self, job: Job) -> None:
        """Create 클릭은 Job당 최대 1회 (스펙 §5, 2차 요구사항 §13)."""
        if job.submit_confirmed:
            raise InvalidStateTransitionError(
                f"{job.id}: 이미 제출이 확인된 작업은 재제출할 수 없음"
            )
        if job.submit_attempted_at is not None:
            raise SubmitStateUnknownError(
                f"{job.id}: 이전 제출 결과가 불명확하여 자동 재제출을 차단함"
            )
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_job_service.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/application/job_service.py suno-browser-agent/tests/unit/test_job_service.py
git commit -m "feat(sp-a): JobService 상태 전환과 제출 가드 추가"
```

---

### Task 7: Locator Catalog 파서와 기본 카탈로그

**Files:**
- Create: `suno-browser-agent/browser/locator_catalog.py`
- Create: `suno-browser-agent/resources/locators/suno.default.json`
- Test: `suno-browser-agent/tests/unit/test_locator_catalog.py`

**Interfaces:**
- Consumes: `core.exceptions.ConfigurationError`, `LocatorNotFoundError`
- Produces: `LocatorSpec(by: str, params: dict[str, str])`(frozen dataclass), `LocatorCatalog`: `load(path: Path) -> LocatorCatalog`, `default() -> LocatorCatalog`, 속성 `version: str`, `candidates(page: str, element: str) -> list[LocatorSpec]`. Plan 2의 Page Object가 `candidates()` 순서대로 fallback 탐색한다. 허용 `by`: `role`, `label`, `placeholder`, `text`, `test_id`, `css`.

카탈로그의 레이블 값은 초기 추정치다. Plan 5의 실제 Suno 수동 E2E에서 JSON만 수정하여 교정한다(코드 변경 없이 복구 — 스펙 §7).

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_locator_catalog.py`:

```python
import json

import pytest

from browser.locator_catalog import LocatorCatalog, LocatorSpec
from core.exceptions import ConfigurationError, LocatorNotFoundError


def test_default_catalog_loads():
    catalog = LocatorCatalog.default()
    assert catalog.version == "2026.07.1"


def test_candidates_preserve_declared_order():
    catalog = LocatorCatalog.default()
    specs = catalog.candidates("create", "prompt_input")
    assert specs[0] == LocatorSpec(
        by="role", params={"role": "textbox", "name": "Song description"}
    )
    assert specs[1].by == "placeholder"


def test_missing_element_raises():
    catalog = LocatorCatalog.default()
    with pytest.raises(LocatorNotFoundError):
        catalog.candidates("create", "no_such_element")
    with pytest.raises(LocatorNotFoundError):
        catalog.candidates("no_such_page", "prompt_input")


def test_invalid_by_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({
            "catalog_version": "x",
            "pages": {"p": {"e": [{"by": "xpath", "value": "//div"}]}},
        }),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError):
        LocatorCatalog.load(bad)


def test_missing_version_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"pages": {}}), encoding="utf-8")
    with pytest.raises(ConfigurationError):
        LocatorCatalog.load(bad)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_locator_catalog.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.locator_catalog'`

- [ ] **Step 3: 최소 구현**

`resources/locators/suno.default.json`:

```json
{
  "catalog_version": "2026.07.1",
  "pages": {
    "login": {
      "login_marker": [
        {"by": "role", "role": "button", "name": "Sign in"}
      ]
    },
    "create": {
      "prompt_input": [
        {"by": "role", "role": "textbox", "name": "Song description"},
        {"by": "placeholder", "value": "Describe your song"}
      ],
      "custom_mode_toggle": [
        {"by": "role", "role": "switch", "name": "Custom"}
      ],
      "title_input": [
        {"by": "placeholder", "value": "Enter song title"}
      ],
      "lyrics_input": [
        {"by": "role", "role": "textbox", "name": "Lyrics"}
      ],
      "style_input": [
        {"by": "role", "role": "textbox", "name": "Style of Music"}
      ],
      "instrumental_toggle": [
        {"by": "role", "role": "switch", "name": "Instrumental"}
      ],
      "create_button": [
        {"by": "role", "role": "button", "name": "Create"}
      ]
    }
  }
}
```

`browser/locator_catalog.py`:

```python
"""중앙 Locator Catalog (스펙 §7, 2차 요구사항 §10).

Locator는 코드에 하드코딩하지 않고 버전 관리되는 JSON에서 불러온다.
Playwright 해석(실제 탐색)은 Plan 2의 Page Object에서 수행한다.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from core.exceptions import ConfigurationError, LocatorNotFoundError

ALLOWED_BY = frozenset({"role", "label", "placeholder", "text", "test_id", "css"})

_DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent
    / "resources" / "locators" / "suno.default.json"
)


@dataclass(frozen=True, eq=True)
class LocatorSpec:
    by: str
    params: dict[str, str]

    def __post_init__(self):
        if self.by not in ALLOWED_BY:
            raise ConfigurationError(f"허용되지 않는 locator 방식: {self.by}")


class LocatorCatalog:
    def __init__(self, version: str, pages: dict[str, dict[str, list[LocatorSpec]]]):
        self.version = version
        self._pages = pages

    @classmethod
    def load(cls, path: Path) -> "LocatorCatalog":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise ConfigurationError(f"catalog 로드 실패: {path}: {e}") from e
        version = data.get("catalog_version")
        if not version:
            raise ConfigurationError(f"catalog_version 누락: {path}")
        pages: dict[str, dict[str, list[LocatorSpec]]] = {}
        for page_name, elements in data.get("pages", {}).items():
            pages[page_name] = {}
            for element_name, specs in elements.items():
                parsed = []
                for raw in specs:
                    raw = dict(raw)
                    by = raw.pop("by", None)
                    if by is None:
                        raise ConfigurationError(
                            f"'by' 누락: {page_name}.{element_name}"
                        )
                    parsed.append(LocatorSpec(by=by, params=raw))
                pages[page_name][element_name] = parsed
        return cls(version=version, pages=pages)

    @classmethod
    def default(cls) -> "LocatorCatalog":
        return cls.load(_DEFAULT_PATH)

    def candidates(self, page: str, element: str) -> list[LocatorSpec]:
        try:
            return self._pages[page][element]
        except KeyError:
            raise LocatorNotFoundError(f"{page}.{element}") from None
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_locator_catalog.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/browser/locator_catalog.py suno-browser-agent/resources suno-browser-agent/tests/unit/test_locator_catalog.py
git commit -m "feat(sp-a): Locator Catalog 파서와 기본 카탈로그 추가"
```

---

### Task 8: 설정 모델과 MVP 가드

**Files:**
- Create: `suno-browser-agent/core/config.py`
- Test: `suno-browser-agent/tests/unit/test_config.py`

**Interfaces:**
- Consumes: `core.exceptions.ConfigurationError`
- Produces: `Settings`(frozen dataclass): 필드 `app_data_dir: Path`, `output_dir: Path`, `browser_channel: str = "chromium"`, `browser_headless: bool = False`, `require_approval_before_create: bool = True`, `max_concurrent_jobs: int = 1`, `navigation_timeout_seconds: int = 60`, `generation_timeout_seconds: int = 900`, `download_timeout_seconds: int = 180`, `diagnostic_screenshot_on_failure: bool = True`, `mcp_transport: str = "stdio"`; 클래스메서드 `default() -> Settings`; 속성 `db_path`, `profile_dir`, `log_dir`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_config.py`:

```python
from pathlib import Path

import pytest

from core.config import Settings
from core.exceptions import ConfigurationError


def make(tmp_path, **kwargs) -> Settings:
    return Settings(
        app_data_dir=tmp_path / "app", output_dir=tmp_path / "out", **kwargs
    )


def test_valid_defaults(tmp_path):
    s = make(tmp_path)
    assert s.browser_channel == "chromium"
    assert s.require_approval_before_create is True
    assert s.db_path == tmp_path / "app" / "db" / "agent.sqlite3"
    assert s.profile_dir == tmp_path / "app" / "BrowserProfile"
    assert s.log_dir == tmp_path / "app" / "logs"


def test_headless_rejected_in_mvp(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, browser_headless=True)


def test_concurrency_must_be_one(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, max_concurrent_jobs=2)


def test_only_stdio_transport(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, mcp_transport="http")


def test_invalid_channel_rejected(tmp_path):
    with pytest.raises(ConfigurationError):
        make(tmp_path, browser_channel="firefox")


def test_default_paths_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    s = Settings.default()
    assert s.app_data_dir == tmp_path / "local" / "MySunoBrowserAgent"
    assert s.output_dir == tmp_path / "home" / "Music" / "MySuno"
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.config'`

- [ ] **Step 3: 최소 구현**

`core/config.py`:

```python
"""애플리케이션 설정 (2차 요구사항 §7). MVP 제약을 생성 시점에 강제한다."""

import os
from dataclasses import dataclass
from pathlib import Path

from core.exceptions import ConfigurationError


@dataclass(frozen=True)
class Settings:
    app_data_dir: Path
    output_dir: Path
    browser_channel: str = "chromium"
    browser_headless: bool = False
    require_approval_before_create: bool = True
    max_concurrent_jobs: int = 1
    navigation_timeout_seconds: int = 60
    generation_timeout_seconds: int = 900
    download_timeout_seconds: int = 180
    diagnostic_screenshot_on_failure: bool = True
    mcp_transport: str = "stdio"

    def __post_init__(self):
        if self.browser_channel not in ("chromium", "msedge"):
            raise ConfigurationError(
                f"지원하지 않는 브라우저 채널: {self.browser_channel}"
            )
        if self.browser_headless:
            raise ConfigurationError("MVP에서는 headless 모드를 지원하지 않음")
        if self.max_concurrent_jobs != 1:
            raise ConfigurationError("MVP에서는 동시 작업 1개만 허용함")
        if self.mcp_transport != "stdio":
            raise ConfigurationError("MVP에서는 stdio transport만 지원함")

    @classmethod
    def default(cls) -> "Settings":
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        home = Path(os.environ.get("USERPROFILE", Path.home()))
        return cls(
            app_data_dir=local / "MySunoBrowserAgent",
            output_dir=home / "Music" / "MySuno",
        )

    @property
    def db_path(self) -> Path:
        return self.app_data_dir / "db" / "agent.sqlite3"

    @property
    def profile_dir(self) -> Path:
        return self.app_data_dir / "BrowserProfile"

    @property
    def log_dir(self) -> Path:
        return self.app_data_dir / "logs"
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_config.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/core/config.py suno-browser-agent/tests/unit/test_config.py
git commit -m "feat(sp-a): 설정 모델과 MVP 가드 추가"
```

---

### Task 9: stderr 로깅, 세션 서비스, FastMCP 서버 스켈레톤

**Files:**
- Create: `suno-browser-agent/core/logging.py`
- Create: `suno-browser-agent/application/session_service.py`
- Create: `suno-browser-agent/tools/session_tools.py`
- Create: `suno-browser-agent/core/server.py`
- Test: `suno-browser-agent/tests/unit/test_logging.py`
- Test: `suno-browser-agent/tests/unit/test_server.py`

**Interfaces:**
- Consumes: `Settings`, `ok()` (Envelope)
- Produces:
  - `setup_logging(log_dir: Path, level: int = logging.INFO) -> None` — stderr + 회전 파일, stdout 금지
  - `SessionStatus(browser_running: bool, logged_in: str, requires_user_action: bool, profile_locked: bool)` dataclass, `SessionService` Protocol(`async def status() -> SessionStatus`), `NullSessionService`
  - `get_session_status(sessions: SessionService) -> dict`(Envelope) — Plan 2에서 실제 브라우저 기반 `SessionService` 구현으로 교체
  - `build_server(settings: Settings, sessions: SessionService | None = None) -> FastMCP`

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_logging.py`:

```python
import logging
import sys

from core.logging import setup_logging


def test_logging_never_uses_stdout(tmp_path):
    setup_logging(tmp_path / "logs")
    handlers = logging.getLogger().handlers
    assert handlers, "핸들러가 등록되어야 함"
    for handler in handlers:
        stream = getattr(handler, "stream", None)
        assert stream is not sys.stdout


def test_log_file_created(tmp_path):
    setup_logging(tmp_path / "logs")
    logging.getLogger("test").info("hello")
    assert (tmp_path / "logs" / "agent.log").exists()
```

`tests/unit/test_server.py`:

```python
from application.session_service import NullSessionService
from core.config import Settings
from core.server import build_server
from tools.session_tools import get_session_status


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


async def test_session_status_tool_registered(tmp_path):
    server = build_server(_settings(tmp_path))
    names = [t.name for t in await server.list_tools()]
    assert "suno_get_session_status" in names


async def test_get_session_status_envelope():
    body = await get_session_status(NullSessionService())
    assert body == {
        "success": True,
        "tool": "suno_get_session_status",
        "data": {
            "browser_running": False,
            "logged_in": "unknown",
            "requires_user_action": False,
            "profile_locked": False,
        },
        "error": None,
        "requires_user_action": False,
        "user_action": None,
    }
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_logging.py tests/unit/test_server.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.logging'`

- [ ] **Step 3: 최소 구현**

`core/logging.py`:

```python
"""로깅 설정. stdout은 MCP 프로토콜 전용이므로 stderr와 파일에만 기록한다."""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def setup_logging(log_dir: Path, level: int = logging.INFO) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    formatter = logging.Formatter(_FORMAT)

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setFormatter(formatter)
    root.addHandler(stderr_handler)

    file_handler = RotatingFileHandler(
        log_dir / "agent.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
```

`application/session_service.py`:

```python
"""브라우저 세션 상태 조회. Plan 2에서 Playwright 기반 구현으로 교체된다."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SessionStatus:
    browser_running: bool
    logged_in: str  # "yes" | "no" | "unknown"
    requires_user_action: bool
    profile_locked: bool


class SessionService(Protocol):
    async def status(self) -> SessionStatus: ...


class NullSessionService:
    """브라우저 계층이 없는 동안 사용하는 기본 구현."""

    async def status(self) -> SessionStatus:
        return SessionStatus(
            browser_running=False,
            logged_in="unknown",
            requires_user_action=False,
            profile_locked=False,
        )
```

`tools/session_tools.py`:

```python
"""세션 상태 MCP 도구. Tool 계층은 브라우저를 직접 조작하지 않는다."""

from dataclasses import asdict

from application.session_service import SessionService
from core.result import ok


async def get_session_status(sessions: SessionService) -> dict:
    status = await sessions.status()
    return ok("suno_get_session_status", asdict(status))


def register(mcp, sessions: SessionService) -> None:
    @mcp.tool()
    async def suno_get_session_status() -> dict:
        """브라우저 실행·로그인·프로필 잠금 상태를 반환한다."""
        return await get_session_status(sessions)
```

`core/server.py`:

```python
"""FastMCP 서버 조립. stdout은 MCP 프로토콜 전용이다."""

from mcp.server.fastmcp import FastMCP

from application.session_service import NullSessionService, SessionService
from core.config import Settings
from tools import session_tools


def build_server(
    settings: Settings, sessions: SessionService | None = None
) -> FastMCP:
    mcp = FastMCP("suno-browser-agent")
    session_tools.register(mcp, sessions or NullSessionService())
    return mcp
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_logging.py tests/unit/test_server.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/core/logging.py suno-browser-agent/core/server.py suno-browser-agent/application/session_service.py suno-browser-agent/tools/session_tools.py suno-browser-agent/tests/unit/test_logging.py suno-browser-agent/tests/unit/test_server.py
git commit -m "feat(sp-a): FastMCP 서버와 세션 상태 도구 추가"
```

---

### Task 10: CLI 진입점과 doctor 기본 점검

**Files:**
- Create: `suno-browser-agent/application/doctor.py`
- Create: `suno-browser-agent/main.py`
- Test: `suno-browser-agent/tests/unit/test_doctor.py`
- Test: `suno-browser-agent/tests/unit/test_cli.py`

**Interfaces:**
- Consumes: `Settings`, `connect`, `LocatorCatalog`, `setup_logging`, `build_server`
- Produces: `CheckResult(name: str, ok: bool, detail: str)`, `run_checks(settings: Settings) -> list[CheckResult]`, `main(argv: list[str] | None = None) -> int`(서브커맨드 `version` / `doctor` / `mcp`). Plan 2~5에서 `browser open`, `profile reset` 서브커맨드가 추가된다. 패키징(`my-suno-agent` 실행 파일 진입점)은 Plan 5에서 처리하고, 그때까지는 `python main.py <command>`로 실행한다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_doctor.py`:

```python
from application.doctor import run_checks
from core.config import Settings


def test_all_checks_pass_with_writable_dirs(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    results = run_checks(settings)
    assert [r.name for r in results] == [
        "app_data_dir", "output_dir", "sqlite", "locator_catalog",
    ]
    assert all(r.ok for r in results), [r.detail for r in results if not r.ok]


def test_catalog_version_reported(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    catalog_check = [r for r in run_checks(settings) if r.name == "locator_catalog"]
    assert catalog_check[0].detail == "2026.07.1"
```

`tests/unit/test_cli.py`:

```python
from main import main


def test_version_command_prints_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_doctor_command_exit_zero_on_success(capsys, monkeypatch, tmp_path):
    from core.config import Settings

    monkeypatch.setattr(
        Settings,
        "default",
        classmethod(
            lambda cls: cls(
                app_data_dir=tmp_path / "app", output_dir=tmp_path / "out"
            )
        ),
    )
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "[OK ] app_data_dir" in out
    assert "[OK ] locator_catalog" in out
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/unit/test_doctor.py tests/unit/test_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'application.doctor'`

- [ ] **Step 3: 최소 구현**

`application/doctor.py`:

```python
"""환경 점검 (스펙 §3.1 doctor). 생성 작업 없이 검사하며 민감정보를 출력하지 않는다."""

from dataclasses import dataclass
from pathlib import Path

from browser.locator_catalog import LocatorCatalog
from core.config import Settings
from core.exceptions import SunoBrowserError
from persistence.database import connect


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def _check_dir(name: str, path: Path) -> CheckResult:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return CheckResult(name, True, str(path))
    except OSError as e:
        return CheckResult(name, False, f"{path}: {e}")


def _check_sqlite(db_path: Path) -> CheckResult:
    try:
        conn = connect(db_path)
        conn.execute("SELECT 1")
        conn.close()
        return CheckResult("sqlite", True, str(db_path))
    except Exception as e:  # noqa: BLE001 - 점검 결과로 보고
        return CheckResult("sqlite", False, str(e))


def _check_catalog() -> CheckResult:
    try:
        catalog = LocatorCatalog.default()
        return CheckResult("locator_catalog", True, catalog.version)
    except SunoBrowserError as e:
        return CheckResult("locator_catalog", False, e.code)


def run_checks(settings: Settings) -> list[CheckResult]:
    return [
        _check_dir("app_data_dir", settings.app_data_dir),
        _check_dir("output_dir", settings.output_dir),
        _check_sqlite(settings.db_path),
        _check_catalog(),
    ]
```

`main.py`:

```python
"""CLI 진입점: python main.py <version|doctor|mcp>"""

import argparse

from core import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="my-suno-agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="버전 출력")
    sub.add_parser("doctor", help="환경 점검")
    sub.add_parser("mcp", help="stdio MCP 서버 실행")
    args = parser.parse_args(argv)

    if args.command == "version":
        print(__version__)
        return 0

    if args.command == "doctor":
        from application.doctor import run_checks
        from core.config import Settings

        results = run_checks(Settings.default())
        for r in results:
            mark = "OK " if r.ok else "FAIL"
            print(f"[{mark}] {r.name}: {r.detail}")
        return 0 if all(r.ok for r in results) else 1

    if args.command == "mcp":
        from core.config import Settings
        from core.logging import setup_logging
        from core.server import build_server

        settings = Settings.default()
        setup_logging(settings.log_dir)
        build_server(settings).run()  # stdio; stdout은 MCP 프로토콜 전용
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m pytest tests/unit/test_doctor.py tests/unit/test_cli.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: 전체 테스트 실행**

Run: `python -m pytest -q`
Expected: 전체 PASS (Task 1~10의 모든 테스트, 실패 0)

- [ ] **Step 6: 수동 스모크 — doctor 실행**

Run: `python main.py doctor`
Expected: 4개 점검 모두 `[OK ]`, 종료 코드 0 (실제 `%LOCALAPPDATA%\MySunoBrowserAgent` 생성됨)

- [ ] **Step 7: 커밋**

```powershell
git add suno-browser-agent/application/doctor.py suno-browser-agent/main.py suno-browser-agent/tests/unit/test_doctor.py suno-browser-agent/tests/unit/test_cli.py
git commit -m "feat(sp-a): CLI 진입점과 doctor 점검 추가"
```

---

## Plan 1 완료 기준

- [ ] `python -m pytest -q` 전체 통과 (Unit 테스트만, 브라우저·Suno 계정 불필요)
- [ ] `python main.py version` → `0.1.0`
- [ ] `python main.py doctor` → 4개 점검 OK, 종료 코드 0
- [ ] `python main.py mcp`를 Claude Code MCP 설정에 등록하면 `suno_get_session_status`가 Envelope 형식으로 응답 (수동 확인, 선택)
- [ ] 커밋 10개(태스크당 1개), 각 커밋에서 테스트 선행 이력 확인 가능

## 스펙 커버리지 (Plan 1 기준)

| 스펙 요구 | 커버 |
|---|---|
| §4 아키텍처(계층·단일 프로세스·디렉터리) | Task 1~10 (browser 실동작 제외) |
| §5 Job 상태·전환·제출 가드 | Task 4, 6 |
| §6 Envelope·stdout 순수성·`suno_get_session_status` | Task 3, 9, 10 |
| §7 예외 계층·Locator Catalog | Task 2, 7 |
| §8 SQLite 스키마(jobs, job_events) | Task 5 |
| §9 Unit 계층 TDD | 전 태스크 |
| §11 THIRD_PARTY_NOTICES·비제휴 고지 | Task 1 |
| 나머지 (§3.1 브라우저·생성·다운로드, §6 나머지 9개 도구, §8 Manifest, §9 Contract/Integration/E2E, §13) | **Plan 2~5에서 커버** (계획 시리즈 표 참조) |
