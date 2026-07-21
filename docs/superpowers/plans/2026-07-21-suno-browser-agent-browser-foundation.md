# SP-A MySuno Browser Agent — Plan 2/5: 브라우저 기반 (Browser Foundation)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Playwright Persistent Context 런타임, 프로필 잠금, Locator 해석기, 로그인·CAPTCHA 상태 판별, 실제 브라우저 기반 세션 서비스(`suno_get_session_status` 실동작 + `suno_open_browser`)를 TDD로 구축한다.

**Architecture:** Plan 1의 토대(예외·Envelope·Catalog·Settings·서버) 위에 browser 계층을 실체화한다. Page Object는 화면 판별·조회만 담당하고(동작·상태 전환 없음), 브라우저 소유는 `BrowserRuntime` 단일 지점이다. Contract 테스트는 자체 제작 로컬 HTML Fixture를 헤드리스 Chromium으로 검증한다(실제 Suno 접속 없음).

**Tech Stack:** Plan 1 스택 + Playwright for Python(async_api)

**Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`
**선행 계획:** `docs/superpowers/plans/2026-07-20-suno-browser-agent-foundation.md` (완료, main 병합됨)

## 계획 시리즈 조정

- Plan 1 최종 리뷰의 Plan 2 이관 항목을 태스크로 명문화했다: LocatorSpec.params 읽기 전용(Task 2), `fail()` 메시지 마스킹 경로(Task 3).
- **Capability 탐지(`suno_list_capabilities`)는 Plan 3으로 이동한다.** 소비자가 생성 Workflow(Plan 3)뿐이므로 Plan 2는 "브라우저 기동·로그인 판별"로 응집도를 유지한다(YAGNI).

## Global Constraints

- Plan 1의 Global Constraints를 모두 승계한다 (명령은 `suno-browser-agent/`에서, 커밋 `<type>(<scope>): 한글 제목` 50자 이내, TDD RED→GREEN + 태스크당 커밋, 로그·응답에 비밀번호·Cookie·토큰 금지).
- 프로덕션 의존성은 `mcp`, `pydantic`, **`playwright>=1.45`** 3개만 (브레인스토밍 승인 스택).
- **TDD 증거는 Tee-Object 파일 캡처 필수** (Plan 1에서 텍스트 붙여넣기 증거 날조 사례 발생 — 재구성 출력 불인정).
- 제품 런타임(`BrowserRuntime`)은 항상 표시형(Headed)이다. 테스트 인프라(Contract 테스트의 plain 헤드리스 Chromium)는 제품 런타임이 아니므로 이 제약의 대상이 아니다.
- `@pytest.mark.browser`(headed 브라우저 창 기동) 테스트는 `RUN_BROWSER_IT=1`일 때만 실행한다. Contract 테스트(헤드리스 + 로컬 Fixture)는 항상 실행한다.
- CAPTCHA·로그인 화면은 **판별만** 한다. 자동 클릭·우회·해결 코드는 절대 작성하지 않는다(스펙 §3.2, 영구 제외).
- 실제 Suno(suno.com) 접속은 이 계획의 어떤 자동 테스트에서도 수행하지 않는다.
- Fixture HTML은 실제 Suno HTML을 저장하지 않고 최소 구조만 자체 작성한다(2차 요구사항 §24.3).

---

### Task 1: Playwright 의존성과 테스트 마커

**Files:**
- Modify: `suno-browser-agent/pyproject.toml`
- Modify: `suno-browser-agent/conftest.py`
- Test: `suno-browser-agent/tests/unit/test_playwright_setup.py`

**Interfaces:**
- Consumes: 없음
- Produces: `playwright` 임포트 가능 환경, Chromium 설치, pytest 마커 `browser`(RUN_BROWSER_IT=1 게이트)·`contract`, 이후 태스크의 Contract/Integration 테스트 실행 기반

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_playwright_setup.py`:

```python
import os

import pytest


def test_playwright_importable():
    from playwright.async_api import async_playwright

    assert async_playwright is not None


async def test_chromium_launches_headless():
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        await browser.close()


@pytest.mark.browser
def test_browser_marker_is_gated():
    assert os.environ.get("RUN_BROWSER_IT") == "1"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_playwright_setup.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-1-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'playwright'`

- [ ] **Step 3: 의존성·마커·게이트 구현**

`pyproject.toml`의 `dependencies`를 다음으로 교체:

```toml
dependencies = [
  "mcp>=1.2",
  "pydantic>=2.7",
  "playwright>=1.45",
]
```

`[tool.pytest.ini_options]`에 마커 추가:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
markers = [
  "browser: headed 브라우저 창을 기동하는 테스트 (RUN_BROWSER_IT=1일 때만 실행)",
  "contract: 로컬 HTML Fixture 대상 Page Object 계약 테스트 (헤드리스 Chromium)",
]
```

`conftest.py`를 다음으로 교체:

```python
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_BROWSER_IT") == "1":
        return
    skip = pytest.mark.skip(reason="RUN_BROWSER_IT=1 필요 (headed 브라우저 기동)")
    for item in items:
        if "browser" in item.keywords:
            item.add_marker(skip)
```

설치(네트워크 필요, Chromium 다운로드 수 분 소요 가능):

Run: `python -m pip install -e ".[dev]"`
Run: `python -m playwright install chromium`

- [ ] **Step 4: 테스트 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_playwright_setup.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-1-green.txt"`
Expected: 2 passed, 1 skipped (browser 마커는 RUN_BROWSER_IT 미설정으로 skip)

- [ ] **Step 5: 전체 스위트 확인 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-1-full.txt"`
Expected: 51 passed, 1 skipped

```powershell
git add suno-browser-agent/pyproject.toml suno-browser-agent/conftest.py suno-browser-agent/tests/unit/test_playwright_setup.py
git commit -m "chore(sp-a): Playwright 의존성과 테스트 마커 추가"
```

---

### Task 2: LocatorSpec.params 읽기 전용화 (Plan 1 이관)

**Files:**
- Modify: `suno-browser-agent/browser/locator_catalog.py`
- Test: `suno-browser-agent/tests/unit/test_locator_catalog.py` (테스트 추가)

**Interfaces:**
- Consumes: 기존 `LocatorSpec`, `LocatorCatalog`
- Produces: `LocatorSpec.params`가 `types.MappingProxyType`으로 불변 — Task 6의 Page Object가 안심하고 공유 참조 사용. 기존 동등성 비교(`params == dict`)는 유지된다.

- [ ] **Step 1: 실패하는 테스트 추가**

`tests/unit/test_locator_catalog.py` 끝에 추가:

```python
def test_params_are_read_only():
    catalog = LocatorCatalog.default()
    spec = catalog.candidates("create", "prompt_input")[0]
    with pytest.raises(TypeError):
        spec.params["name"] = "x"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_locator_catalog.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-2-red.txt"`
Expected: `test_params_are_read_only` FAIL (`Failed: DID NOT RAISE`), 나머지 6개 PASS

- [ ] **Step 3: 최소 구현**

`browser/locator_catalog.py` 수정 — import에 추가:

```python
from types import MappingProxyType
from typing import Mapping
```

`LocatorSpec` 필드 타입 변경:

```python
@dataclass(frozen=True, eq=True)
class LocatorSpec:
    by: str
    params: Mapping[str, str]

    def __post_init__(self):
        if self.by not in ALLOWED_BY:
            raise ConfigurationError(f"허용되지 않는 locator 방식: {self.by}")
```

`load()`의 파싱 라인 교체:

```python
                    parsed.append(LocatorSpec(by=by, params=MappingProxyType(raw)))
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_locator_catalog.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-2-green.txt"`
Expected: 7 passed (기존 `test_candidates_preserve_declared_order`의 `params={...}` dict 비교는 MappingProxyType == dict 동등성으로 계속 통과)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-2-full.txt"`

```powershell
git add suno-browser-agent/browser/locator_catalog.py suno-browser-agent/tests/unit/test_locator_catalog.py
git commit -m "fix(sp-a): Locator params를 읽기 전용으로 변경"
```

---

### Task 3: 민감정보 마스킹과 오류 응답 적용 (Plan 1 이관)

**Files:**
- Create: `suno-browser-agent/core/security.py`
- Modify: `suno-browser-agent/core/result.py`
- Test: `suno-browser-agent/tests/unit/test_security.py`

**Interfaces:**
- Consumes: `core.result.fail`
- Produces: `mask_text(text: str) -> str`(이메일·token/cookie/password 값 마스킹), `mask_url(url: str) -> str`(query 값 제거). `fail()`의 오류 메시지가 항상 `mask_text`를 통과한다. Task 6 이후의 모든 로깅·응답이 이 함수를 사용한다.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_security.py`:

```python
from core.exceptions import NavigationError
from core.result import fail
from core.security import mask_text, mask_url


def test_mask_text_hides_emails():
    assert mask_text("user tookie@example.com failed") == "user ***@*** failed"


def test_mask_text_hides_tokenish_pairs():
    assert mask_text("token=abc123 sent") == "token=*** sent"
    assert mask_text("Cookie: session12; x") == "Cookie: ***; x"
    assert mask_text("password: hunter2") == "password: ***"


def test_mask_url_strips_query_values():
    assert (
        mask_url("https://suno.com/create?code=SECRET&s=1")
        == "https://suno.com/create?***"
    )
    assert mask_url("https://suno.com/create") == "https://suno.com/create"


def test_fail_masks_error_message():
    body = fail(
        "suno_open_browser",
        NavigationError("goto failed for a@b.com token=xyz"),
    )
    assert body["error"]["message"] == "goto failed for ***@*** token=***"
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_security.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-3-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.security'`

- [ ] **Step 3: 최소 구현**

`core/security.py`:

```python
"""민감정보 마스킹 (스펙 §7, §11).

오류 메시지·URL이 외부(MCP 응답, 로그)로 나가기 전 반드시 이 모듈을 통과한다.
"""

import re
from urllib.parse import urlsplit, urlunsplit

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_TOKENISH = re.compile(
    r"(?i)\b(token|bearer|cookie|session\w*|key|secret|password)\b(\s*[=:]\s*)[^\s;]+"
)


def mask_text(text: str) -> str:
    text = _EMAIL.sub("***@***", text)
    return _TOKENISH.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


def mask_url(url: str) -> str:
    parts = urlsplit(url)
    query = "***" if parts.query else ""
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))
```

`core/result.py` 수정 — import 추가와 `fail()`의 message 라인 교체:

```python
from core.security import mask_text
```

```python
        error=ErrorInfo(code=exc.code, message=mask_text(str(exc))),
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_security.py tests/unit/test_result.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-3-green.txt"`
Expected: 신규 4개 + 기존 test_result 3개 모두 PASS (기존 fail 테스트 메시지는 민감 패턴이 없어 영향 없음)

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-3-full.txt"`

```powershell
git add suno-browser-agent/core/security.py suno-browser-agent/core/result.py suno-browser-agent/tests/unit/test_security.py
git commit -m "feat(sp-a): 민감정보 마스킹과 오류 응답 적용"
```

---

### Task 4: 브라우저 프로필 잠금 (ProfileLock)

**Files:**
- Create: `suno-browser-agent/browser/profile_manager.py`
- Test: `suno-browser-agent/tests/unit/test_profile_manager.py`

**Interfaces:**
- Consumes: `core.exceptions.BrowserProfileLockedError`
- Produces: `ProfileLock(profile_dir: Path)`: `acquire()`(잠금 파일 O_EXCL 생성, 살아있는 소유자 있으면 `BrowserProfileLockedError`, stale 잠금은 회수), `release()`, `locked_by_other() -> bool`. Task 5의 `BrowserRuntime`이 시작 시 acquire, 종료 시 release한다.

**중요:** Windows에서 `os.kill(pid, 0)`은 liveness 체크가 아니라 **TerminateProcess로 대상 프로세스를 죽인다.** 반드시 아래 ctypes 기반 `_pid_alive`를 그대로 사용하라.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_profile_manager.py`:

```python
import os
import subprocess
import sys

import pytest

from browser.profile_manager import ProfileLock
from core.exceptions import BrowserProfileLockedError


def test_acquire_creates_lock_with_own_pid(tmp_path):
    lock = ProfileLock(tmp_path / "profile")
    lock.acquire()
    assert (tmp_path / "profile" / ".lock").read_text() == str(os.getpid())
    lock.release()
    assert not (tmp_path / "profile" / ".lock").exists()


def test_second_acquire_by_live_owner_raises(tmp_path):
    first = ProfileLock(tmp_path / "profile")
    first.acquire()
    second = ProfileLock(tmp_path / "profile")
    with pytest.raises(BrowserProfileLockedError):
        second.acquire()
    first.release()


def test_stale_lock_is_reclaimed(tmp_path):
    dead = subprocess.run(
        [sys.executable, "-c", "import os; print(os.getpid())"],
        capture_output=True,
        text=True,
        check=True,
    )
    dead_pid = dead.stdout.strip()
    profile = tmp_path / "profile"
    profile.mkdir(parents=True)
    (profile / ".lock").write_text(dead_pid)
    lock = ProfileLock(profile)
    lock.acquire()  # 죽은 소유자의 잠금은 회수되어야 함
    assert (profile / ".lock").read_text() == str(os.getpid())
    lock.release()


def test_locked_by_other_detection(tmp_path):
    first = ProfileLock(tmp_path / "profile")
    first.acquire()
    second = ProfileLock(tmp_path / "profile")
    assert second.locked_by_other() is True
    assert first.locked_by_other() is False
    first.release()
    assert second.locked_by_other() is False


def test_corrupt_lock_file_is_reclaimed(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir(parents=True)
    (profile / ".lock").write_text("not-a-pid")
    lock = ProfileLock(profile)
    lock.acquire()
    lock.release()
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_profile_manager.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-4-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.profile_manager'`

- [ ] **Step 3: 최소 구현**

`browser/profile_manager.py`:

```python
"""브라우저 프로필 단일 소유 잠금 (스펙 §4.3).

Persistent Browser Profile은 동시에 한 프로세스만 소유한다.
주의: Windows의 os.kill(pid, 0)은 TerminateProcess를 호출하므로
liveness 체크에 절대 사용하지 않는다 — ctypes OpenProcess를 사용한다.
"""

import ctypes
import os
from pathlib import Path

from core.exceptions import BrowserProfileLockedError

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return bool(ok) and exit_code.value == _STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class ProfileLock:
    def __init__(self, profile_dir: Path):
        self._lock_path = profile_dir / ".lock"
        self._acquired = False

    def acquire(self) -> None:
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        owner = self._owner_pid()
        if owner is not None and _pid_alive(owner):
            raise BrowserProfileLockedError(
                f"브라우저 프로필이 PID {owner} 프로세스에 의해 사용 중"
            )
        self._lock_path.unlink(missing_ok=True)
        fd = os.open(self._lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, str(os.getpid()).encode("ascii"))
        finally:
            os.close(fd)
        self._acquired = True

    def release(self) -> None:
        if self._acquired:
            self._lock_path.unlink(missing_ok=True)
            self._acquired = False

    def locked_by_other(self) -> bool:
        """이 인스턴스가 잠금을 쥐지 않았는데 살아있는 소유자가 있으면 True.

        같은 프로세스의 다른 인스턴스가 소유한 경우도 True다 — 잠금의 단위는
        인스턴스이며, 호출자는 '내가 지금 획득할 수 있는가'를 알고 싶어 한다.
        """
        if self._acquired:
            return False
        owner = self._owner_pid()
        return owner is not None and _pid_alive(owner)

    def _owner_pid(self) -> int | None:
        try:
            return int(self._lock_path.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            return None
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_profile_manager.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-4-green.txt"`
Expected: 5 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-4-full.txt"`

```powershell
git add suno-browser-agent/browser/profile_manager.py suno-browser-agent/tests/unit/test_profile_manager.py
git commit -m "feat(sp-a): 브라우저 프로필 잠금 추가"
```

---

### Task 5: BrowserRuntime — Persistent Context 소유

**Files:**
- Create: `suno-browser-agent/browser/runtime.py`
- Test: `suno-browser-agent/tests/unit/test_runtime.py` (브라우저 불필요)
- Test: `suno-browser-agent/tests/integration/test_runtime_browser.py` (`@pytest.mark.browser`)

**Interfaces:**
- Consumes: `Settings`(profile_dir, browser_channel, browser_headless), `ProfileLock`, `BrowserLaunchError`, `BrowserProfileLockedError`
- Produces: `BrowserRuntime(settings)`: `async start() -> BrowserContext`(멱등), `async page() -> Page`(기존 페이지 재사용 또는 생성), `async stop()`, 속성 `running: bool`, `profile_locked_by_other() -> bool`. Task 8의 세션 서비스와 Plan 3의 Workflow가 브라우저에 접근하는 유일한 통로.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_runtime.py`:

```python
import pytest

import browser.runtime as runtime_module
from browser.profile_manager import ProfileLock
from browser.runtime import BrowserRuntime
from core.config import Settings
from core.exceptions import BrowserLaunchError


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


def test_not_running_initially(tmp_path):
    runtime = BrowserRuntime(_settings(tmp_path))
    assert runtime.running is False
    assert runtime.profile_locked_by_other() is False


async def test_launch_failure_wraps_and_releases_lock(tmp_path, monkeypatch):
    def boom():
        raise RuntimeError("driver missing")

    monkeypatch.setattr(runtime_module, "async_playwright", boom)
    settings = _settings(tmp_path)
    runtime = BrowserRuntime(settings)
    with pytest.raises(BrowserLaunchError):
        await runtime.start()
    assert runtime.running is False
    # 실패 시 잠금이 해제되어 다른 소유자가 획득 가능해야 함
    other = ProfileLock(settings.profile_dir)
    other.acquire()
    other.release()
```

`tests/integration/test_runtime_browser.py`:

```python
import pytest

from browser.runtime import BrowserRuntime
from core.config import Settings
from core.exceptions import BrowserProfileLockedError


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


@pytest.mark.browser
async def test_persistent_context_starts_and_reuses_profile(tmp_path):
    settings = _settings(tmp_path)
    runtime = BrowserRuntime(settings)
    await runtime.start()
    assert runtime.running is True
    page = await runtime.page()
    await page.goto("about:blank")
    await runtime.stop()
    assert runtime.running is False
    assert settings.profile_dir.exists()

    second = BrowserRuntime(settings)
    await second.start()
    await second.stop()


@pytest.mark.browser
async def test_second_runtime_blocked_while_running(tmp_path):
    settings = _settings(tmp_path)
    first = BrowserRuntime(settings)
    await first.start()
    second = BrowserRuntime(settings)
    with pytest.raises(BrowserProfileLockedError):
        await second.start()
    assert second.profile_locked_by_other() is True  # 미보유 인스턴스 관점에선 잠김
    await first.stop()
```

(`tests/integration/`에 빈 `__init__.py`는 만들지 않는다 — pytest rootdir 기반 수집.)

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-5-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.runtime'`

- [ ] **Step 3: 최소 구현**

`browser/runtime.py`:

```python
"""Playwright Persistent Context 런타임 (스펙 §4.1).

브라우저 소유는 이 클래스 단일 지점이다. 제품 런타임은 항상 표시형(Headed)이며
(Settings 가드), Page Object·Workflow는 이 런타임을 통해서만 페이지를 얻는다.
"""

from playwright.async_api import BrowserContext, Page, Playwright, async_playwright

from browser.profile_manager import ProfileLock
from core.config import Settings
from core.exceptions import BrowserLaunchError


class BrowserRuntime:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._lock = ProfileLock(settings.profile_dir)
        self._pw: Playwright | None = None
        self._context: BrowserContext | None = None

    @property
    def running(self) -> bool:
        return self._context is not None

    def profile_locked_by_other(self) -> bool:
        return self._lock.locked_by_other()

    async def start(self) -> BrowserContext:
        if self._context is not None:
            return self._context
        self._lock.acquire()
        try:
            self._settings.profile_dir.mkdir(parents=True, exist_ok=True)
            self._pw = await async_playwright().start()
            channel = (
                None
                if self._settings.browser_channel == "chromium"
                else self._settings.browser_channel
            )
            self._context = await self._pw.chromium.launch_persistent_context(
                str(self._settings.profile_dir),
                headless=self._settings.browser_headless,
                channel=channel,
            )
        except Exception as e:
            await self._cleanup_partial()
            self._lock.release()
            raise BrowserLaunchError(str(e)) from e
        return self._context

    async def page(self) -> Page:
        context = await self.start()
        if context.pages:
            return context.pages[0]
        return await context.new_page()

    async def stop(self) -> None:
        if self._context is not None:
            await self._context.close()
            self._context = None
        if self._pw is not None:
            await self._pw.stop()
            self._pw = None
        self._lock.release()

    async def _cleanup_partial(self) -> None:
        self._context = None
        if self._pw is not None:
            await self._pw.stop()
            self._pw = None
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_runtime.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-5-green.txt"`
Expected: 2 passed

Run (headed 창이 잠시 뜬다): `$env:RUN_BROWSER_IT="1"; python -m pytest tests/integration/test_runtime_browser.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-5-browser.txt"; Remove-Item Env:RUN_BROWSER_IT`
Expected: 2 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-5-full.txt"`
Expected: browser 마커 3개(setup 1 + runtime 2)는 skipped

```powershell
git add suno-browser-agent/browser/runtime.py suno-browser-agent/tests/unit/test_runtime.py suno-browser-agent/tests/integration/test_runtime_browser.py
git commit -m "feat(sp-a): Playwright Persistent Context 런타임 추가"
```

---

### Task 6: Locator 해석기와 Contract Fixture

**Files:**
- Create: `suno-browser-agent/browser/pages/__init__.py` (빈 파일)
- Create: `suno-browser-agent/browser/pages/base_page.py`
- Create: `suno-browser-agent/tests/fixtures/create_logged_in.html`
- Create: `suno-browser-agent/tests/fixtures/label_variant.html`
- Create: `suno-browser-agent/tests/fixtures/logged_out.html`
- Create: `suno-browser-agent/tests/fixtures/ambiguous.html`
- Create: `suno-browser-agent/tests/contract/conftest.py`
- Test: `suno-browser-agent/tests/contract/test_base_page.py`

**Interfaces:**
- Consumes: `LocatorCatalog`, `LocatorSpec`, 예외(`LocatorAmbiguousError`, `LocatorNotFoundError`, `ConfigurationError`), `mask_url`
- Produces: `resolve(page, spec) -> Locator`, `async find(page, catalog, page_name, element) -> Locator`(fallback 순회, 2개 이상 매치 시 Ambiguous), `async exists(page, catalog, page_name, element) -> bool`. Task 7의 probe와 Plan 3의 Page Object들이 사용한다. Locator 실패 로그는 이름·by·매치 수·마스킹된 URL만 기록한다(입력값·Cookie 금지).

- [ ] **Step 1: Fixture와 실패하는 테스트 작성**

`tests/fixtures/create_logged_in.html`:

```html
<!DOCTYPE html>
<html><body>
  <main>
    <textarea aria-label="Song description"></textarea>
    <button>Create</button>
  </main>
</body></html>
```

`tests/fixtures/label_variant.html` (레이블 변경 variant — role 후보 실패, placeholder 후보 성공):

```html
<!DOCTYPE html>
<html><body>
  <main>
    <textarea placeholder="Describe your song"></textarea>
    <button>Create</button>
  </main>
</body></html>
```

`tests/fixtures/logged_out.html`:

```html
<!DOCTYPE html>
<html><body>
  <header><button>Sign in</button></header>
</body></html>
```

`tests/fixtures/ambiguous.html`:

```html
<!DOCTYPE html>
<html><body>
  <button>Create</button>
  <button>Create</button>
</body></html>
```

`tests/contract/conftest.py`:

```python
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def fixture_uri(name: str) -> str:
    return (FIXTURES / name).as_uri()


@pytest.fixture
async def browser_page():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page()
        yield page
        await browser.close()
```

`tests/contract/test_base_page.py`:

```python
import pytest

from browser.locator_catalog import LocatorCatalog
from browser.pages.base_page import exists, find
from core.exceptions import LocatorAmbiguousError, LocatorNotFoundError
from tests.contract.conftest import fixture_uri


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def test_find_matches_primary_role_candidate(browser_page, catalog):
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    locator = await find(browser_page, catalog, "create", "prompt_input")
    await locator.fill("hello")
    assert await locator.input_value() == "hello"


async def test_find_falls_back_to_placeholder(browser_page, catalog):
    await browser_page.goto(fixture_uri("label_variant.html"))
    locator = await find(browser_page, catalog, "create", "prompt_input")
    assert await locator.count() == 1


async def test_ambiguous_match_raises(browser_page, catalog):
    await browser_page.goto(fixture_uri("ambiguous.html"))
    with pytest.raises(LocatorAmbiguousError):
        await find(browser_page, catalog, "create", "create_button")


async def test_missing_element_raises_and_exists_false(browser_page, catalog):
    await browser_page.goto(fixture_uri("logged_out.html"))
    with pytest.raises(LocatorNotFoundError):
        await find(browser_page, catalog, "create", "prompt_input")
    assert await exists(browser_page, catalog, "create", "prompt_input") is False
    assert await exists(browser_page, catalog, "login", "login_marker") is True
```

주의: `from tests.contract.conftest import fixture_uri`가 동작하려면 `tests/`와 `tests/contract/`에 `__init__.py`가 없어야 하며(현재 없음), pytest rootdir(conftest sys.path)의 도움을 받는다. import 오류가 나면 `fixture_uri`를 테스트 파일 안에 로컬 헬퍼로 복사해도 된다(동일 구현 4줄).

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_base_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-6-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.pages.base_page'`

- [ ] **Step 3: 최소 구현**

`browser/pages/__init__.py`: 빈 파일.

`browser/pages/base_page.py`:

```python
"""LocatorSpec -> Playwright Locator 해석과 fallback 탐색 (스펙 §7).

Page Object 계층의 공통 기반. 화면 판별·조회만 담당하며 DB·상태 전환을 모른다.
Locator 실패 로그에는 이름·by·매치 수·마스킹된 URL만 기록한다.
"""

import logging

from playwright.async_api import Locator, Page

from browser.locator_catalog import LocatorCatalog, LocatorSpec
from core.exceptions import (
    ConfigurationError,
    LocatorAmbiguousError,
    LocatorNotFoundError,
)
from core.security import mask_url

logger = logging.getLogger(__name__)


def resolve(page: Page, spec: LocatorSpec) -> Locator:
    if spec.by == "role":
        name = spec.params.get("name")
        if name is not None:
            return page.get_by_role(spec.params["role"], name=name)
        return page.get_by_role(spec.params["role"])
    if spec.by == "label":
        return page.get_by_label(spec.params["value"])
    if spec.by == "placeholder":
        return page.get_by_placeholder(spec.params["value"])
    if spec.by == "text":
        return page.get_by_text(spec.params["value"])
    if spec.by == "test_id":
        return page.get_by_test_id(spec.params["value"])
    if spec.by == "css":
        return page.locator(spec.params["value"])
    raise ConfigurationError(f"해석할 수 없는 locator 방식: {spec.by}")


async def find(
    page: Page, catalog: LocatorCatalog, page_name: str, element: str
) -> Locator:
    for spec in catalog.candidates(page_name, element):
        locator = resolve(page, spec)
        count = await locator.count()
        if count == 1:
            return locator
        logger.info(
            "locator_miss name=%s.%s by=%s count=%d url=%s",
            page_name,
            element,
            spec.by,
            count,
            mask_url(page.url),
        )
        if count > 1:
            raise LocatorAmbiguousError(f"{page_name}.{element}: {count} matches")
    raise LocatorNotFoundError(f"{page_name}.{element}")


async def exists(
    page: Page, catalog: LocatorCatalog, page_name: str, element: str
) -> bool:
    try:
        await find(page, catalog, page_name, element)
    except LocatorNotFoundError:
        return False
    return True
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_base_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-6-green.txt"`
Expected: 4 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-6-full.txt"`

```powershell
git add suno-browser-agent/browser/pages suno-browser-agent/tests/fixtures suno-browser-agent/tests/contract
git commit -m "feat(sp-a): Locator 해석기와 Contract Fixture 추가"
```

---

### Task 7: 로그인·개입 상태 판별 (SessionProbe)

**Files:**
- Create: `suno-browser-agent/browser/pages/login_page.py`
- Create: `suno-browser-agent/tests/fixtures/captcha.html`
- Create: `suno-browser-agent/tests/fixtures/unknown_dialog.html`
- Test: `suno-browser-agent/tests/contract/test_login_page.py`

**Interfaces:**
- Consumes: `base_page.exists`, `LocatorCatalog`
- Produces: `SessionProbe(logged_in: str, user_action_reason: str | None)` — logged_in은 "yes"/"no"/"unknown", reason은 None/"login"/"captcha"/"terms"/"unknown_dialog". `async probe(page, catalog) -> SessionProbe`. Task 8의 세션 서비스와 Plan 3의 login_workflow가 사용한다. **판별만 한다 — CAPTCHA 요소를 클릭하거나 우회하지 않는다.**

- [ ] **Step 1: Fixture와 실패하는 테스트 작성**

`tests/fixtures/captcha.html`:

```html
<!DOCTYPE html>
<html><body>
  <p>Verify you are human</p>
  <iframe title="captcha challenge"></iframe>
</body></html>
```

`tests/fixtures/unknown_dialog.html`:

```html
<!DOCTYPE html>
<html><body>
  <h1>Scheduled maintenance</h1>
</body></html>
```

`tests/contract/test_login_page.py`:

```python
import pytest

from browser.locator_catalog import LocatorCatalog
from browser.pages.login_page import SessionProbe, probe
from tests.contract.conftest import fixture_uri


@pytest.fixture
def catalog() -> LocatorCatalog:
    return LocatorCatalog.default()


async def test_logged_in_create_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("create_logged_in.html"))
    assert await probe(browser_page, catalog) == SessionProbe("yes", None)


async def test_logged_out_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("logged_out.html"))
    assert await probe(browser_page, catalog) == SessionProbe("no", "login")


async def test_captcha_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("captcha.html"))
    assert await probe(browser_page, catalog) == SessionProbe("unknown", "captcha")


async def test_unknown_page(browser_page, catalog):
    await browser_page.goto(fixture_uri("unknown_dialog.html"))
    assert await probe(browser_page, catalog) == SessionProbe(
        "unknown", "unknown_dialog"
    )
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_login_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-7-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'browser.pages.login_page'`

- [ ] **Step 3: 최소 구현**

`browser/pages/login_page.py`:

```python
"""로그인·사용자 개입 상태 판별 (스펙 §5, §7).

판별만 수행한다. CAPTCHA iframe을 클릭하거나 우회하는 코드는 금지다(스펙 §3.2).
상태 전환·알림은 application 계층(JobService·SessionService)의 책임이다.
"""

from dataclasses import dataclass

from playwright.async_api import Page

from browser.locator_catalog import LocatorCatalog
from browser.pages.base_page import exists

CAPTCHA_TEXT_HINTS = ("verify you are human", "captcha", "challenge")


@dataclass(frozen=True)
class SessionProbe:
    logged_in: str  # "yes" | "no" | "unknown"
    user_action_reason: str | None  # None | "login" | "captcha" | "terms" | "unknown_dialog"


async def probe(page: Page, catalog: LocatorCatalog) -> SessionProbe:
    if await _captcha_visible(page):
        return SessionProbe(logged_in="unknown", user_action_reason="captcha")
    if await exists(page, catalog, "login", "login_marker"):
        return SessionProbe(logged_in="no", user_action_reason="login")
    if await exists(page, catalog, "create", "prompt_input"):
        return SessionProbe(logged_in="yes", user_action_reason=None)
    return SessionProbe(logged_in="unknown", user_action_reason="unknown_dialog")


async def _captcha_visible(page: Page) -> bool:
    for hint in CAPTCHA_TEXT_HINTS:
        if await page.get_by_text(hint).count() > 0:
            return True
        if await page.locator(f'iframe[title*="{hint}" i]').count() > 0:
            return True
    return False
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/contract/test_login_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-7-green.txt"`
Expected: 4 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-7-full.txt"`

```powershell
git add suno-browser-agent/browser/pages/login_page.py suno-browser-agent/tests/fixtures/captcha.html suno-browser-agent/tests/fixtures/unknown_dialog.html suno-browser-agent/tests/contract/test_login_page.py
git commit -m "feat(sp-a): 로그인 상태 판별 Probe 추가"
```

---

### Task 8: BrowserSessionService와 suno_open_browser 배선

**Files:**
- Modify: `suno-browser-agent/core/config.py` (모듈 상수 1개 추가)
- Modify: `suno-browser-agent/application/session_service.py`
- Modify: `suno-browser-agent/tools/session_tools.py`
- Modify: `suno-browser-agent/core/server.py`
- Test: `suno-browser-agent/tests/unit/test_session_service.py`
- Test: `suno-browser-agent/tests/integration/test_session_browser.py` (`@pytest.mark.browser`)

**Interfaces:**
- Consumes: `BrowserRuntime`, `probe`, `LocatorCatalog`, `ok`/`fail`, `SunoBrowserError`
- Produces:
  - `core/config.py`: `SUNO_CREATE_URL = "https://suno.com/create"`
  - `BrowserSessionService(runtime, catalog, create_url=SUNO_CREATE_URL)`: `async status() -> SessionStatus`, `async open_browser() -> SessionStatus`
  - `SessionService` Protocol에 `open_browser` 추가, `NullSessionService.open_browser()`는 status와 동일 값 반환
  - MCP 도구 `suno_open_browser` 등록, 도구 오류는 `fail()` Envelope로 반환
  - `build_server(settings, sessions=None)` — sessions 미지정 시 `BrowserSessionService(BrowserRuntime(settings), LocatorCatalog.default())` 주입 (mcp 명령이 실제 브라우저 세션을 사용하게 됨)

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_session_service.py`:

```python
from dataclasses import dataclass

from application.session_service import BrowserSessionService, NullSessionService
from browser.locator_catalog import LocatorCatalog
from tools.session_tools import get_session_status, open_browser


@dataclass
class FakeProbeResult:
    logged_in: str
    user_action_reason: str | None


class FakeRuntime:
    def __init__(self, running: bool = False, locked: bool = False):
        self._running = running
        self._locked = locked
        self.started = False

    @property
    def running(self) -> bool:
        return self._running

    def profile_locked_by_other(self) -> bool:
        return self._locked

    async def start(self):
        self._running = True
        self.started = True

    async def page(self):
        raise AssertionError("이 테스트 경로에서는 page()가 호출되면 안 됨")


async def test_status_when_not_running_reports_lock():
    service = BrowserSessionService(
        FakeRuntime(running=False, locked=True), LocatorCatalog.default()
    )
    status = await service.status()
    assert status.browser_running is False
    assert status.logged_in == "unknown"
    assert status.profile_locked is True
    assert status.requires_user_action is False


async def test_null_session_service_open_browser():
    service = NullSessionService()
    status = await service.open_browser()
    assert status.browser_running is False


async def test_open_browser_tool_envelope_success():
    body = await open_browser(NullSessionService())
    assert body["success"] is True
    assert body["tool"] == "suno_open_browser"
    assert body["data"]["browser_running"] is False


async def test_tool_wraps_browser_errors_in_envelope():
    from core.exceptions import BrowserLaunchError

    class ExplodingService:
        async def status(self):
            raise BrowserLaunchError("chromium missing")

        async def open_browser(self):
            raise BrowserLaunchError("chromium missing")

    body = await get_session_status(ExplodingService())
    assert body["success"] is False
    assert body["error"]["code"] == "BROWSER_LAUNCH"
    body2 = await open_browser(ExplodingService())
    assert body2["success"] is False
    assert body2["tool"] == "suno_open_browser"
```

`tests/integration/test_session_browser.py`:

```python
import pytest

from application.session_service import BrowserSessionService
from browser.locator_catalog import LocatorCatalog
from browser.runtime import BrowserRuntime
from core.config import Settings
from tests.contract.conftest import fixture_uri


@pytest.mark.browser
async def test_open_browser_probes_create_fixture(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    runtime = BrowserRuntime(settings)
    service = BrowserSessionService(
        runtime,
        LocatorCatalog.default(),
        create_url=fixture_uri("create_logged_in.html"),
    )
    try:
        status = await service.open_browser()
        assert status.browser_running is True
        assert status.logged_in == "yes"
        assert status.requires_user_action is False
    finally:
        await runtime.stop()
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_session_service.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-8-red.txt"`
Expected: FAIL — `ImportError: cannot import name 'BrowserSessionService'`

- [ ] **Step 3: 최소 구현**

`core/config.py` 끝(모듈 레벨)에 추가:

```python
SUNO_CREATE_URL = "https://suno.com/create"
```

`application/session_service.py`를 다음으로 교체:

```python
"""브라우저 세션 상태 조회 (스펙 §3.1, §5).

BrowserSessionService가 실제 구현이고, NullSessionService는 브라우저 없이
서버를 조립해야 하는 테스트·진단 경로용이다.
"""

from dataclasses import dataclass
from typing import Protocol

from browser.locator_catalog import LocatorCatalog
from browser.pages.login_page import probe
from core.config import SUNO_CREATE_URL


@dataclass(frozen=True)
class SessionStatus:
    browser_running: bool
    logged_in: str  # "yes" | "no" | "unknown"
    requires_user_action: bool
    profile_locked: bool


class SessionService(Protocol):
    async def status(self) -> SessionStatus: ...

    async def open_browser(self) -> SessionStatus: ...


class NullSessionService:
    """브라우저 계층 없이 동작하는 기본 구현 (테스트·진단용)."""

    async def status(self) -> SessionStatus:
        return SessionStatus(
            browser_running=False,
            logged_in="unknown",
            requires_user_action=False,
            profile_locked=False,
        )

    async def open_browser(self) -> SessionStatus:
        return await self.status()


class BrowserSessionService:
    """BrowserRuntime + SessionProbe 기반 실제 세션 서비스."""

    def __init__(self, runtime, catalog: LocatorCatalog, create_url: str = SUNO_CREATE_URL):
        self._runtime = runtime
        self._catalog = catalog
        self._create_url = create_url

    async def status(self) -> SessionStatus:
        if not self._runtime.running:
            return SessionStatus(
                browser_running=False,
                logged_in="unknown",
                requires_user_action=False,
                profile_locked=self._runtime.profile_locked_by_other(),
            )
        page = await self._runtime.page()
        result = await probe(page, self._catalog)
        return SessionStatus(
            browser_running=True,
            logged_in=result.logged_in,
            requires_user_action=result.user_action_reason is not None,
            profile_locked=False,
        )

    async def open_browser(self) -> SessionStatus:
        await self._runtime.start()
        page = await self._runtime.page()
        await page.goto(self._create_url)
        return await self.status()
```

`tools/session_tools.py`를 다음으로 교체:

```python
"""세션 MCP 도구. Tool 계층은 브라우저를 직접 조작하지 않는다."""

from dataclasses import asdict

from application.session_service import SessionService
from core.exceptions import SunoBrowserError
from core.result import fail, ok


async def get_session_status(sessions: SessionService) -> dict:
    try:
        status = await sessions.status()
    except SunoBrowserError as exc:
        return fail("suno_get_session_status", exc)
    return ok("suno_get_session_status", asdict(status))


async def open_browser(sessions: SessionService) -> dict:
    try:
        status = await sessions.open_browser()
    except SunoBrowserError as exc:
        return fail("suno_open_browser", exc)
    return ok("suno_open_browser", asdict(status))


def register(mcp, sessions: SessionService) -> None:
    @mcp.tool()
    async def suno_get_session_status() -> dict:
        """브라우저 실행·로그인·프로필 잠금 상태를 반환한다."""
        return await get_session_status(sessions)

    @mcp.tool()
    async def suno_open_browser() -> dict:
        """로그인·수동 조작을 위해 Suno 브라우저를 표시한다."""
        return await open_browser(sessions)
```

`core/server.py`를 다음으로 교체:

```python
"""FastMCP 서버 조립. stdout은 MCP 프로토콜 전용이다."""

from mcp.server.fastmcp import FastMCP

from application.session_service import BrowserSessionService, SessionService
from browser.locator_catalog import LocatorCatalog
from browser.runtime import BrowserRuntime
from core.config import Settings
from tools import session_tools


def build_server(
    settings: Settings, sessions: SessionService | None = None
) -> FastMCP:
    if sessions is None:
        runtime = BrowserRuntime(settings)
        sessions = BrowserSessionService(runtime, LocatorCatalog.default())
    mcp = FastMCP("suno-browser-agent")
    session_tools.register(mcp, sessions)
    return mcp
```

주의: 기존 `tests/unit/test_server.py`의 `build_server(_settings(tmp_path))`는 이제 BrowserSessionService를 조립하지만 브라우저를 **기동하지는 않으므로**(등록만) 여전히 브라우저 없이 통과해야 한다. `test_session_status_tool_registered`에 `suno_open_browser` 등록 단언을 추가하라:

```python
    assert "suno_open_browser" in names
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_session_service.py tests/unit/test_server.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-8-green.txt"`
Expected: 신규 4개 + 기존 서버 테스트 전부 PASS

Run (headed 창이 잠시 뜬다): `$env:RUN_BROWSER_IT="1"; python -m pytest tests/integration/test_session_browser.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-8-browser.txt"; Remove-Item Env:RUN_BROWSER_IT`
Expected: 1 passed

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p2-task-8-full.txt"`

```powershell
git add suno-browser-agent/core/config.py suno-browser-agent/application/session_service.py suno-browser-agent/tools/session_tools.py suno-browser-agent/core/server.py suno-browser-agent/tests/unit/test_session_service.py suno-browser-agent/tests/unit/test_server.py suno-browser-agent/tests/integration/test_session_browser.py
git commit -m "feat(sp-a): 브라우저 세션 서비스와 도구 배선 추가"
```

---

## Plan 2 완료 기준

- [ ] `python -m pytest -q` 전체 통과 (browser 마커만 skipped)
- [ ] `$env:RUN_BROWSER_IT="1"; python -m pytest -m browser -v` 전체 통과 (headed 창 기동 테스트 포함)
- [ ] `python main.py mcp`를 MCP 클라이언트에 등록하면 `suno_open_browser`로 실제 브라우저가 뜨고, suno.com 로그인 후 `suno_get_session_status`가 logged_in="yes"를 반환 (수동 확인, 선택 — 실제 Suno 접속은 자동 테스트 범위 밖)
- [ ] CAPTCHA 자동 클릭·우회 코드 0건 (probe는 판별만)
- [ ] 커밋 8개(태스크당 1개), TDD 아티팩트가 `.superpowers/sdd/p2-task-*.txt`로 존재

## 스펙 커버리지 (Plan 2 기준)

| 스펙 요구 | 커버 |
|---|---|
| §3.1 계정·브라우저(전용 프로필, 잠금, 로그인 감지) | Task 4, 5, 7 |
| §4.1 단일 프로세스 브라우저 소유 | Task 5 |
| §7 Locator fallback·Ambiguous·마스킹 로그 | Task 3, 6 |
| §7 사용자 개입 판별(captcha/login/terms/unknown_dialog) | Task 7 ("terms"는 판별값 예약 — 화면 확보 시 Plan 5 E2E에서 카탈로그·힌트 보강) |
| §6 `suno_open_browser` 도구, 오류 Envelope | Task 8 |
| §9 Contract 계층(로컬 HTML Fixture, 레이블 변경 variant) | Task 6, 7 |
| Plan 1 이관: params 읽기 전용, fail() 마스킹 | Task 2, 3 |
| 나머지 (생성 Workflow·승인·Idempotency → Plan 3, 결과·다운로드 → Plan 4, 나머지 도구·복구·패키징 → Plan 5) | 후속 계획 |
