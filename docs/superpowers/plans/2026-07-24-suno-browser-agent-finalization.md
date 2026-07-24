# SP-A MySuno Browser Agent — Plan 7/7: MVP 마무리 (Finalization)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** SP-A MVP를 완성한다 — 재시작 복구(§22.3), 셀렉터·마스킹 하드닝, Windows 토스트 알림, doctor 완성·CLI(browser open/profile reset)·graceful shutdown, wheel 패키징 구성. 실제 Suno 수동 E2E는 **사용자 실행 전용 스캐폴드**로 제공하되 자동 실행하지 않는다.

**Architecture:** 기존 계층 유지. 신규는 `application/recovery_service.py`, `notifications/` 모듈. 알림은 프로덕션 의존성 없이 Windows 내장 PowerShell 토스트로 셸아웃하고, 테스트는 `NullNotifier`로 대체한다. 워커 핸들러 모델·상태 머신은 불변이며 복구는 "재클릭 없이 화면 조사"(스펙 §22.3)를 지킨다.

**Tech Stack:** 기존과 동일 (프로덕션 deps 여전히 mcp/pydantic/playwright 3개 — 신규 의존성 없음). **Spec:** `docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`

## Plan 6 최종 리뷰 선행 태스크 반영 지도와 스펙 오너 결정

| 선행 항목 | 반영 |
|---|---|
| #1 재시작 복구(§22.3) + 기동 시 wake | Task 1 |
| #2 실 Suno 수동 E2E + 카탈로그 교정 | Task 6 (**사용자 실행 전용** — 자동 테스트 아님) |
| #3 알림(승인·개입·완료/실패) | Task 3 |
| #4 다중 WAITING 폴링 공정성 확충 + run() 최후 방어 재장전 | Task 1 (복구 테스트에 편승) |
| #5 capability_snapshots·approvals 전용 테이블 | **결정: 도입하지 않음(YAGNI).** job_events "approved" 이벤트로 승인 감사 충족(Plan 6). capability는 실소비자 없어 미도입 — 스펙 §8은 "예시"이며 MVP 인수 기준(§30)은 이를 요구하지 않음 |
| #6 base_page.goto `__cause__` 마스킹 + Minor #4 예외 코드 | Task 2 |
| #7 워커 graceful shutdown + 타임아웃 전면 배선 | Task 4 |
| #8 doctor 완성, 패키징 | Task 4, 5 |
| #9 pytest-timeout 도입 | **결정: 도입하지 않음(사용자 미승인 신규 dev 의존성).** Task 5의 hang 방지는 개별 async 테스트가 자체 관찰창을 이미 asyncio.wait_for로 감쌈. CI 전역 안전장치가 필요해지면 사용자 승인 후 별도 도입 |
| #10 conftest 구식 주석 | Task 2 (편승) |

**패키징 범위 결정(스펙 오너):** 전체 src-layout 단일 패키지 리네임(~40파일 import 변경)은 6개 계획의 안정된 테스트를 완성 직전에 흔들 위험이 커 **MVP 후속으로 문서화**한다. 이 계획은 wheel이 빌드·설치 가능하도록 하는 **최소 정상 구성**(resources 포함, `[project.scripts]` 엔트리, hatch 패키지 명시)만 한다. ProfileLock 열린 핸들 잠금(stale 동시 회수 잔여 창)도 Windows 전용·결정적 테스트 곤란·저확률이라 **문서화된 잔여 리스크**로 남긴다.

## Global Constraints

- Plan 1~6의 Global Constraints 전부 승계. **프로덕션 deps 3개 유지(신규 의존성 금지).**
- **TDD 증거 Tee-Object 캡처 필수, 캡처 txt 편집 절대 금지.**
- 복구는 재클릭하지 않는다: `SUBMITTING` 상태 Job은 화면 조사로 제출 여부만 판정한다(스펙 §22.3, 2차 요구사항 §12.3).
- 알림·로그에 Cookie·토큰·비밀번호·가사 전문 금지(2차 요구사항 §21.2).
- 실제 Suno(suno.com) 접속은 이 계획의 **어떤 자동 테스트에서도 수행하지 않는다**. Task 6 스캐폴드는 `RUN_SUNO_E2E=1`에서만, 사용자가 직접 실행한다.

---

### Task 1: RecoveryService — 재시작 복구와 기동 시 워커 기동

**Files:**
- Create: `suno-browser-agent/application/recovery_service.py`
- Modify: `suno-browser-agent/application/app_context.py` (recovery 필드)
- Modify: `suno-browser-agent/core/server.py` (기동 시 복구+wake는 도구 호출 시 lazy — 아래 설계 참조)
- Test: `suno-browser-agent/tests/unit/test_recovery.py` (신규)

**설계:** 복구는 "상태 정리"만 한다(브라우저 미기동). 서버는 이벤트 루프가 없는 조립 시점에 워커를 못 띄우므로, **첫 도구 호출 시 `worker.ensure_started()`가 이미 호출**되며(Plan 5), 워커의 `_next_job`이 복구된 QUEUED/WAITING Job을 집는다. RecoveryService는 조립 시 1회 실행되어 재시작 시점의 어정쩡한 상태를 안전 상태로 되돌린다.

**Interfaces:**
- `RecoveryService(repo, job_service)`: `recover() -> dict` — 반환 `{"requeued": [...], "needs_investigation": [...], "user_action": [...]}`
  - `SUBMITTING` Job: **재클릭 금지** — `USER_ACTION_REQUIRED(reason="submit_unknown")`로 전환하고 needs_investigation에 기록(사용자가 화면 확인 후 resume/cancel)
  - `STARTING_BROWSER`/`CHECKING_LOGIN`/`NAVIGATING`/`FILLING_FORM`: 브라우저 세션이 사라졌으므로 안전하게 `QUEUED`로 되돌림(재개 시 처음부터 — 아직 제출 전이라 안전). 단 상태 머신상 역방향 전이가 불허되므로 **PAUSED 경유**(active→PAUSED→QUEUED)로 되돌린다.
  - `WAITING_FOR_GENERATION`/`RESULT_DETECTED`/`DOWNLOADING`: 그대로 둔다(워커가 재기동 후 폴/다운로드 재개 — 이 상태들은 핸들러가 이어받음). user_action 목록엔 기존 `USER_ACTION_REQUIRED` Job을 담아 알림 대상으로 표시.
- `AppContext.build`가 `recovery = RecoveryService(repo, job_service)`를 필드로 노출(자동 실행은 하지 않음 — 호출자가 결정).

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_recovery.py`:

```python
import pytest

from application.app_context import AppContext
from application.recovery_service import RecoveryService
from core.config import Settings
from core.types import JobState, JobType


@pytest.fixture
def ctx(tmp_path):
    return AppContext.build(
        Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    )


def _job_at(ctx, state):
    job = ctx.job_service.create_job(JobType.GENERATE, {"prompt": "x"})
    path = [
        JobState.STARTING_BROWSER, JobState.CHECKING_LOGIN, JobState.NAVIGATING,
        JobState.FILLING_FORM, JobState.SUBMITTING,
        JobState.WAITING_FOR_GENERATION, JobState.RESULT_DETECTED,
        JobState.DOWNLOADING,
    ]
    for s in path:
        ctx.job_service.transition(job, s)
        if s == state:
            return job
    return job


def test_submitting_job_goes_to_user_action_not_reclick(ctx):
    job = _job_at(ctx, JobState.SUBMITTING)
    report = RecoveryService(ctx.repo, ctx.job_service).recover()
    loaded = ctx.repo.get(job.id)
    assert loaded.state == JobState.USER_ACTION_REQUIRED
    assert loaded.user_action_reason == "submit_unknown"
    assert job.id in report["needs_investigation"]


def test_pre_submit_states_requeued(ctx):
    job = _job_at(ctx, JobState.FILLING_FORM)
    report = RecoveryService(ctx.repo, ctx.job_service).recover()
    assert ctx.repo.get(job.id).state == JobState.QUEUED
    assert job.id in report["requeued"]


def test_waiting_states_left_alone(ctx):
    job = _job_at(ctx, JobState.WAITING_FOR_GENERATION)
    RecoveryService(ctx.repo, ctx.job_service).recover()
    assert ctx.repo.get(job.id).state == JobState.WAITING_FOR_GENERATION


def test_context_exposes_recovery(ctx):
    assert isinstance(ctx.recovery, RecoveryService)
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_recovery.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-1-red.txt"`
Expected: FAIL — `ModuleNotFoundError: No module named 'application.recovery_service'`

- [ ] **Step 3: 최소 구현**

`application/recovery_service.py`:

```python
"""재시작 복구 (스펙 §22.3). 재클릭 없이 상태만 안전화한다.

SUBMITTING은 제출 여부가 불확실하므로 절대 재클릭하지 않고 사용자 조사로 넘긴다.
제출 전 상태(브라우저 세션 소실)는 PAUSED 경유로 QUEUED에 되돌려 처음부터 재개한다.
WAITING 이후는 워커가 재기동 후 이어받는다.
"""

from application.job_service import JobService
from core.types import JobState
from persistence.repositories import JobRepository

_PRE_SUBMIT = (
    JobState.STARTING_BROWSER,
    JobState.CHECKING_LOGIN,
    JobState.NAVIGATING,
    JobState.FILLING_FORM,
    JobState.AWAITING_APPROVAL,
)
_RESUMABLE_TAIL = (
    JobState.WAITING_FOR_GENERATION,
    JobState.RESULT_DETECTED,
    JobState.DOWNLOADING,
)


class RecoveryService:
    def __init__(self, repo: JobRepository, job_service: JobService):
        self._repo = repo
        self._svc = job_service

    def recover(self) -> dict:
        report = {"requeued": [], "needs_investigation": [], "user_action": []}

        for job in self._repo.list_jobs(state=JobState.SUBMITTING, limit=1000):
            from core.exceptions import SubmitStateUnknownError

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
                self._svc.transition(job, JobState.PAUSED)
                self._svc.transition(job, JobState.QUEUED)
                report["requeued"].append(job.id)

        for job in self._repo.list_jobs(
            state=JobState.USER_ACTION_REQUIRED, limit=1000
        ):
            report["user_action"].append(job.id)

        return report
```

`application/app_context.py`: import에 `from application.recovery_service import RecoveryService` 추가, dataclass에 `recovery: RecoveryService` 필드 추가, `build`에서 `recovery=RecoveryService(repo, job_service)`를 반환에 포함(job_service 생성 뒤).

`core/server.py`: 변경 불필요(복구 실행은 Task 4의 CLI `mcp` 진입점에서 배선). 이 태스크에서는 컨텍스트 노출까지만.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_recovery.py tests/unit/test_app_context.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-1-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-1-full.txt"`

```powershell
git add suno-browser-agent/application/recovery_service.py suno-browser-agent/application/app_context.py suno-browser-agent/tests/unit/test_recovery.py
git commit -m "feat(sp-a): 재시작 복구 서비스 추가"
```

---

### Task 2: 셀렉터·마스킹 하드닝

**Files:**
- Modify: `suno-browser-agent/browser/pages/feed_page.py` (`_card` 셀렉터 이스케이프)
- Modify: `suno-browser-agent/browser/pages/base_page.py` (`goto`의 `__cause__` 마스킹)
- Modify: `suno-browser-agent/application/worker.py` (Minor #4 다운로드 예외 코드)
- Modify: `suno-browser-agent/tests/contract/conftest.py` (구식 주석 1줄)
- Test: `suno-browser-agent/tests/unit/test_base_page_goto.py` (추가), `tests/contract/test_feed_page.py` (추가)

**Interfaces:**
- `feed_page._card`: `data-song-id` 값을 CSS 속성 이스케이프해 따옴표 포함 id에서 셀렉터 파손 방지. Playwright `page.locator`는 CSS를 받으므로 값의 `"`·`\`를 이스케이프.
- `base_page.goto`: `NavigationError`의 `__cause__`(PlaywrightError)가 diagnostics에서 저장될 때 원본 URL이 새지 않도록, 래핑 시 원인 예외 메시지도 마스킹된 사본으로 재생성(원본 체인 대신 마스킹된 메시지의 새 예외를 cause로).
- `worker._download_results`: 다운로드 단계 전체를 감싸는 상위 예외가 `NavigationError`로 오진되지 않도록, 다운로드 실패는 이미 per-card로 격리되어 있고 `DownloadError`만 raise되므로 `process`의 `except SunoBrowserError`가 정확히 `DOWNLOAD` 코드로 처리한다(현행 확인 + 테스트로 고정).

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_base_page_goto.py` 끝에 추가:

```python
async def test_goto_cause_does_not_leak_url():
    class _LeakyError(PlaywrightError):
        pass

    class _LeakyPage:
        async def goto(self, url):
            raise _LeakyError(f"failed loading {url}")

    with pytest.raises(NavigationError) as exc_info:
        await goto(_LeakyPage(), "https://suno.com/create?token=SECRET")
    chained = str(exc_info.value.__cause__) if exc_info.value.__cause__ else ""
    assert "SECRET" not in str(exc_info.value)
    assert "SECRET" not in chained
```

`tests/contract/test_feed_page.py` 끝에 추가:

```python
async def test_card_id_with_quote_does_not_break_selector(browser_page, catalog):
    html = (
        '<!DOCTYPE html><html><body><section>'
        '<article data-song-id=\'a"b\'><a download="x" '
        'href="data:audio/mpeg;base64,SUQzBAA=">Download</a></article>'
        '</section></body></html>'
    )
    await browser_page.set_content(html)
    feed = FeedPage(browser_page, catalog)
    assert 'a"b' in await feed.card_ids()
    assert await feed.is_complete('a"b') is True
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_base_page_goto.py tests/contract/test_feed_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-2-red.txt"`
Expected: cause 누출 FAIL, 따옴표 id 셀렉터 FAIL

- [ ] **Step 3: 최소 구현**

`browser/pages/base_page.py`의 `goto`를 교체:

```python
async def goto(page: Page, url: str) -> None:
    """page.goto의 Playwright 원시 예외를 NavigationError로 래핑한다.

    원인 예외 메시지에도 원본 URL이 들어갈 수 있으므로, 마스킹된 메시지의
    새 예외를 __cause__로 연결해 diagnostics 저장 시에도 누출되지 않게 한다.
    """
    masked = mask_url(url)
    try:
        await page.goto(url)
    except PlaywrightError as e:
        raise NavigationError(f"페이지 이동 실패: {masked}") from NavigationError(
            f"원인: {mask_text(str(e))}"
        )
```

(import에 `from core.security import mask_text, mask_url` 확인 — 기존 mask_url import에 mask_text 추가.)

`browser/pages/feed_page.py`의 `_card`를 교체 (import에 없으면 추가):

```python
    def _card(self, card_id: str):
        escaped = card_id.replace("\\", "\\\\").replace('"', '\\"')
        return self._page.locator(f'article[data-song-id="{escaped}"]')
```

`worker._download_results`: 현행 유지(per-card 격리 + DownloadError만 raise). 아래 회귀 테스트로 DOWNLOAD 코드를 고정(이미 Plan 6에 `test_all_downloads_fail_marks_job_failed` 존재 — 추가 불요). `tests/contract/conftest.py`의 `set_default_timeout(3000)` 주석을 `# 3s — contract 테스트의 요소·다운로드 대기 상한`으로 갱신.

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_base_page_goto.py tests/contract/test_feed_page.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-2-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-2-full.txt"`

```powershell
git add suno-browser-agent/browser/pages/base_page.py suno-browser-agent/browser/pages/feed_page.py suno-browser-agent/tests/contract/conftest.py suno-browser-agent/tests/unit/test_base_page_goto.py suno-browser-agent/tests/contract/test_feed_page.py
git commit -m "fix(sp-a): 셀렉터 이스케이프와 원인 예외 마스킹 추가"
```

---

### Task 3: 알림 서비스 (Windows 토스트)

**Files:**
- Create: `suno-browser-agent/notifications/__init__.py`, `notifications/base.py`, `notifications/windows.py`, `notifications/null.py`
- Test: `suno-browser-agent/tests/unit/test_notifications.py` (신규)

**Interfaces:**
- `Notifier` Protocol: `notify(title: str, message: str) -> None`
- `NullNotifier`: no-op (테스트·비Windows 기본)
- `WindowsToastNotifier`: PowerShell 셸아웃으로 토스트(신규 의존성 없음). 제목·메시지에서 `mask_text` 적용(누출 방지). PowerShell 실패는 삼킨다(알림 실패가 워크플로를 막지 않음).
- `build_notifier() -> Notifier`: Windows면 `WindowsToastNotifier`, 아니면 `NullNotifier`.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_notifications.py`:

```python
from notifications.base import Notifier
from notifications.null import NullNotifier
from notifications.windows import WindowsToastNotifier


def test_null_notifier_is_noop():
    NullNotifier().notify("t", "m")  # 예외 없이 통과


def test_null_satisfies_protocol():
    assert isinstance(NullNotifier(), Notifier)


def test_windows_notifier_masks_and_swallows(monkeypatch):
    calls = {}

    def fake_run(args, **kwargs):
        calls["script"] = args

    monkeypatch.setattr("notifications.windows.subprocess.run", fake_run)
    WindowsToastNotifier().notify("로그인 필요", "token=SECRET 확인")
    joined = " ".join(calls["script"])
    assert "SECRET" not in joined
    assert "token=***" in joined


def test_windows_notifier_swallows_errors(monkeypatch):
    def boom(args, **kwargs):
        raise OSError("no powershell")

    monkeypatch.setattr("notifications.windows.subprocess.run", boom)
    WindowsToastNotifier().notify("t", "m")  # 예외 전파 안 됨
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_notifications.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-3-red.txt"`

- [ ] **Step 3: 최소 구현**

`notifications/__init__.py`: 빈 파일.

`notifications/base.py`:

```python
"""알림 서비스 계약. 승인·개입·완료/실패를 사용자에게 알린다."""

from typing import Protocol


class Notifier(Protocol):
    def notify(self, title: str, message: str) -> None: ...
```

`notifications/null.py`:

```python
"""비Windows·테스트용 no-op 알림."""


class NullNotifier:
    def notify(self, title: str, message: str) -> None:
        return None
```

`notifications/windows.py`:

```python
"""Windows 토스트 알림 (프로덕션 의존성 없이 PowerShell 셸아웃).

제목·메시지는 mask_text를 통과시켜 토큰·이메일 누출을 막는다.
PowerShell 실패는 삼킨다 — 알림 실패가 워크플로를 중단시키지 않는다.
"""

import subprocess

from core.security import mask_text

_TEMPLATE = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications,"
    " ContentType=WindowsRuntime] > $null; "
    "$t=[Windows.UI.Notifications.ToastNotificationManager]::"
    "GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
    "$n=$t.GetElementsByTagName('text'); "
    "$n.Item(0).AppendChild($t.CreateTextNode('{title}')) > $null; "
    "$n.Item(1).AppendChild($t.CreateTextNode('{message}')) > $null; "
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier"
    "('MySuno Browser Agent').Show("
    "[Windows.UI.Notifications.ToastNotification]::new($t))"
)


def _sanitize(text: str) -> str:
    return mask_text(text).replace("'", " ").replace("\n", " ")[:200]


class WindowsToastNotifier:
    def notify(self, title: str, message: str) -> None:
        script = _TEMPLATE.format(
            title=_sanitize(title), message=_sanitize(message)
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                timeout=10,
                capture_output=True,
            )
        except Exception:  # noqa: BLE001 - 알림 실패는 워크플로를 막지 않는다
            return None
```

`notifications/__init__.py`에 팩토리 추가:

```python
import os

from notifications.base import Notifier
from notifications.null import NullNotifier


def build_notifier() -> Notifier:
    if os.name == "nt":
        from notifications.windows import WindowsToastNotifier

        return WindowsToastNotifier()
    return NullNotifier()
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_notifications.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-3-green.txt"`

주의: `_sanitize`가 작은따옴표를 공백으로 치환하므로 PowerShell 인젝션과 `token=***`의 `=`는 보존된다. 테스트의 `"token=***" in joined` 검증을 위해 mask_text가 먼저 적용됨을 확인하라.

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-3-full.txt"`

```powershell
git add suno-browser-agent/notifications suno-browser-agent/tests/unit/test_notifications.py
git commit -m "feat(sp-a): Windows 토스트 알림 서비스 추가"
```

---

### Task 4: 워커 알림 배선·graceful shutdown·doctor 완성·CLI

**Files:**
- Modify: `suno-browser-agent/application/worker.py` (알림 배선, notifier 주입)
- Modify: `suno-browser-agent/application/app_context.py` (notifier 필드)
- Modify: `suno-browser-agent/browser/runtime.py` (이미 stop 있음 — graceful 확인용 테스트만)
- Modify: `suno-browser-agent/application/doctor.py` (playwright·profile 점검 추가)
- Modify: `suno-browser-agent/main.py` (mcp 시 복구 실행, `browser open`/`profile reset` 서브커맨드)
- Test: `tests/unit/test_worker.py`, `tests/unit/test_doctor.py`, `tests/unit/test_cli.py` (각 추가)

**Interfaces:**
- `JobWorker(ctx, create_url=..., poll_interval=..., notifier=None)` — notifier 미지정 시 `NullNotifier`. UAR 주차 시 `notify("사용자 조치 필요", reason)`, COMPLETED 시 `notify("생성 완료", job_id)`, FAILED 시 `notify("생성 실패", error_code)`.
- `AppContext`에 `notifier: Notifier` 필드, `build`에서 `build_notifier()`.
- `doctor.run_checks`에 `playwright_browser`(chromium 실행 파일 존재)·`profile_dir` 점검 추가.
- `main.py`: `mcp`에서 `AppContext.build` 후 `ctx.recovery.recover()` 실행(복구), `browser open`(프로필로 브라우저 표시 후 종료 대기 없이 반환은 곤란 — 동기 실행), `profile reset`(프로필 디렉터리 삭제 확인).

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_worker.py` 끝에:

```python
async def test_worker_notifies_on_user_action(ctx, monkeypatch):
    import application.worker as worker_module
    from browser.pages.login_page import SessionProbe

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
```

`tests/unit/test_doctor.py` 끝에:

```python
def test_run_checks_includes_playwright_and_profile(tmp_path):
    from application.doctor import run_checks
    from core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    names = [r.name for r in run_checks(settings)]
    assert "playwright_browser" in names
    assert "profile_dir" in names
```

`tests/unit/test_cli.py` 끝에:

```python
def test_profile_reset_removes_profile(tmp_path, monkeypatch, capsys):
    from core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    settings.profile_dir.mkdir(parents=True)
    (settings.profile_dir / "marker").write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        Settings, "default", classmethod(lambda cls: settings)
    )
    from main import main

    assert main(["profile", "reset", "--yes"]) == 0
    assert not settings.profile_dir.exists()
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_worker.py tests/unit/test_doctor.py tests/unit/test_cli.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-4-red.txt"`

- [ ] **Step 3: 최소 구현**

`application/worker.py`: import에 `from notifications.base import Notifier`, `from notifications.null import NullNotifier`. `__init__`에 `notifier: Notifier | None = None` 추가, `self._notifier = notifier or NullNotifier()`. `_check_login`의 UAR 전환 뒤에 `self._notifier.notify("사용자 조치 필요", result.user_action_reason or "login")`. `process`의 예외 → FAILED 전환 뒤 `self._notifier.notify("생성 실패", str(exc.code))`(SunoBrowserError는 .code, 일반 예외는 "UNKNOWN"). `_download_results`의 COMPLETED 전환 뒤 `self._notifier.notify("생성 완료", job.id)`.

`application/app_context.py`: import·필드·`build`에 `notifier=build_notifier()` 추가(`from notifications import build_notifier`), `JobWorker`를 여기서 만들지 않으므로 notifier는 필드로만 노출.

`core/server.py`: `AppContext.build` 후 `JobWorker(ctx, notifier=ctx.notifier)`로 워커 생성(기존 `JobWorker(ctx)` → notifier 주입).

`application/doctor.py`: `run_checks`에 두 점검 추가:

```python
def _check_playwright() -> CheckResult:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            path = pw.chromium.executable_path
        from pathlib import Path

        ok = Path(path).exists()
        return CheckResult("playwright_browser", ok, path if ok else "미설치")
    except Exception as e:  # noqa: BLE001
        return CheckResult("playwright_browser", False, str(e))
```

그리고 `_check_dir("profile_dir", settings.profile_dir)`를 목록에 추가, `run_checks` 반환에 `_check_playwright()`도 포함.

`main.py`: `mcp` 분기에서 `build_server` 전에 `AppContext.build(settings).recovery.recover()` 실행(복구 로그는 stderr). `browser`/`profile` 서브커맨드 추가:

```python
    sub.add_parser("browser", help="브라우저 열기").add_argument("action", choices=["open"])
    profile_parser = sub.add_parser("profile", help="프로필 관리")
    profile_parser.add_argument("action", choices=["reset"])
    profile_parser.add_argument("--yes", action="store_true")
```

`profile reset` 처리:

```python
    if args.command == "profile" and args.action == "reset":
        import shutil
        from core.config import Settings

        settings = Settings.default()
        if not args.yes:
            print("프로필을 삭제하려면 --yes를 붙이세요")
            return 1
        if settings.profile_dir.exists():
            shutil.rmtree(settings.profile_dir)
        print(f"프로필 삭제됨: {settings.profile_dir}")
        return 0
```

(`browser open`은 실제 브라우저를 띄우므로 자동 테스트 대상 아님 — 구현만 하고 수동 확인. asyncio.run으로 `AppContext.build(...).sessions.open_browser()` 호출 후 반환.)

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_worker.py tests/unit/test_doctor.py tests/unit/test_cli.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-4-green.txt"`

- [ ] **Step 5: 전체 스위트 + doctor 스모크 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-4-full.txt"`
Run: `python main.py doctor 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-4-doctor.txt"` (6개 점검 확인)

```powershell
git add suno-browser-agent/application/worker.py suno-browser-agent/application/app_context.py suno-browser-agent/application/doctor.py suno-browser-agent/core/server.py suno-browser-agent/main.py suno-browser-agent/tests/unit/test_worker.py suno-browser-agent/tests/unit/test_doctor.py suno-browser-agent/tests/unit/test_cli.py
git commit -m "feat(sp-a): 알림 배선과 doctor·CLI 완성"
```

---

### Task 5: wheel 패키징 구성

**Files:**
- Modify: `suno-browser-agent/pyproject.toml`
- Modify: `suno-browser-agent/README.md` (실행·패키징 안내 + 후속 하드닝 명시)
- Test: `suno-browser-agent/tests/unit/test_packaging.py` (신규)

**Interfaces:** wheel에 `resources/`(기본 카탈로그) 포함, `[project.scripts] my-suno-agent = "main:main"` 엔트리, hatch 패키지·강제 포함 명시. 리소스 접근이 wheel 설치 위치에서도 동작하도록 `LocatorCatalog._DEFAULT_PATH`는 이미 `__file__` 상대이므로 패키지에 포함만 되면 유효.

- [ ] **Step 1: 실패하는 테스트 작성**

`tests/unit/test_packaging.py`:

```python
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parent.parent.parent / "pyproject.toml"


def _config() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def test_entry_point_declared():
    cfg = _config()
    assert cfg["project"]["scripts"]["my-suno-agent"] == "main:main"


def test_resources_force_included():
    cfg = _config()
    force = cfg["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert any("resources" in k for k in force)


def test_production_deps_unchanged():
    cfg = _config()
    deps = cfg["project"]["dependencies"]
    names = {d.split(">=")[0].split("==")[0].strip() for d in deps}
    assert names == {"mcp", "pydantic", "playwright"}
```

- [ ] **Step 2: 실패 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_packaging.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-5-red.txt"`

- [ ] **Step 3: 최소 구현**

`pyproject.toml`에 추가/수정:

```toml
[project.scripts]
my-suno-agent = "main:main"

[tool.hatch.build.targets.wheel]
packages = ["core", "application", "browser", "persistence", "tools", "notifications"]

[tool.hatch.build.targets.wheel.force-include]
"resources" = "resources"
"main.py" = "main.py"
```

(`main.py`를 wheel에 포함해 엔트리포인트가 동작하게 한다. `notifications` 패키지도 packages 목록에 추가.)

`README.md`에 섹션 추가:

```markdown
## 실행

- 개발: `python main.py mcp` (stdio MCP 서버), `python main.py doctor`
- 설치 후: `my-suno-agent mcp`

## 후속 하드닝 (MVP 이후)

- 전체 src-layout 단일 패키지(`suno_browser_agent`) 마이그레이션 — 현재는 flat
  패키지 구성으로, site-packages 최상위 이름 충돌을 피하려면 재구성 필요.
- ProfileLock을 열린 핸들 기반 OS 파일 잠금으로 강화 (stale 동시 회수 잔여 창 봉쇄).
- CI 전역 타임아웃(pytest-timeout) 도입 검토.
```

- [ ] **Step 4: 통과 확인 (Tee-Object 캡처)**

Run: `python -m pytest tests/unit/test_packaging.py -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-5-green.txt"`

- [ ] **Step 5: 전체 스위트 후 커밋**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-5-full.txt"`

```powershell
git add suno-browser-agent/pyproject.toml suno-browser-agent/README.md suno-browser-agent/tests/unit/test_packaging.py
git commit -m "chore(sp-a): wheel 패키징 구성과 후속 하드닝 문서화"
```

---

### Task 6: 실제 Suno 수동 E2E 스캐폴드 (사용자 실행 전용)

**Files:**
- Create: `suno-browser-agent/tests/e2e/test_real_suno.py`
- Create: `suno-browser-agent/tests/e2e/README.md`
- Modify: `suno-browser-agent/conftest.py` (e2e 마커 게이트)

**중요:** 이 태스크는 스캐폴드와 문서만 만든다. **subagent는 실제 Suno에 접속하는 테스트를 절대 실행하지 않는다** — `RUN_SUNO_E2E=1`이 없으면 전부 skip된다. 실행은 사용자가 자기 계정으로 직접 한다.

**Interfaces:** `@pytest.mark.e2e` 마커(RUN_SUNO_E2E=1 게이트), 실제 브라우저로 로그인 상태 확인·최소 1곡 생성·다운로드·Manifest 검증 절차. 카탈로그 교정 지침 문서.

- [ ] **Step 1: 게이트와 스캐폴드 작성 (RED 없음 — 실행 게이트 테스트)**

`conftest.py`의 `pytest_collection_modifyitems`에 e2e 게이트 추가 (기존 browser 게이트 옆):

```python
    if os.environ.get("RUN_SUNO_E2E") != "1":
        skip_e2e = pytest.mark.skip(reason="RUN_SUNO_E2E=1 필요 (실제 Suno 계정·크레딧)")
        for item in items:
            if "e2e" in item.keywords:
                item.add_marker(skip_e2e)
```

`pyproject.toml`의 markers에 `"e2e: 실제 Suno 계정 접속 테스트 (RUN_SUNO_E2E=1일 때만, 크레딧 소모)"` 추가.

`tests/e2e/test_real_suno.py`:

```python
"""실제 Suno 수동 E2E (사용자 실행 전용).

RUN_SUNO_E2E=1 없이는 전부 skip된다. CI 자동 실행 금지. 실제 크레딧을 소모하며
사용자가 브라우저 앞에서 CAPTCHA·로그인을 직접 처리해야 한다.
"""

import os

import pytest

pytestmark = pytest.mark.e2e


@pytest.mark.skipif(
    os.environ.get("RUN_SUNO_E2E") != "1", reason="실제 Suno 접속 필요"
)
async def test_session_status_reports_login(tmp_path):
    from application.app_context import AppContext
    from core.config import Settings

    ctx = AppContext.build(
        Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    )
    try:
        status = await ctx.sessions.open_browser()
        # 최초 실행 시 로그인 화면 — 사용자가 로그인 후 재확인
        assert status.logged_in in ("yes", "no", "unknown")
    finally:
        await ctx.runtime.stop()
```

`tests/e2e/README.md`: 실행 절차(전용 계정 준비, `$env:RUN_SUNO_E2E="1"`, 최초 로그인, 카탈로그 교정 방법 — 실제 Suno DOM에서 role/label 확인 후 `resources/locators/suno.default.json` 갱신, catalog_version 증가)를 기록.

- [ ] **Step 2: 게이트 동작 확인 (Tee-Object 캡처 — RUN_SUNO_E2E 미설정)**

Run: `python -m pytest tests/e2e/ -v 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-6-gated.txt"`
Expected: 전부 skipped (RUN_SUNO_E2E 미설정)

- [ ] **Step 3~4: 전체 스위트에서 e2e가 skip되는지 확인**

Run: `python -m pytest -q 2>&1 | Tee-Object -FilePath "D:\sources\github\MOODORA-Agent\.superpowers\sdd\p7-task-6-full.txt"`
Expected: 기존 통과 + e2e skipped 추가 (실제 Suno 접속 0회)

- [ ] **Step 5: 커밋**

```powershell
git add suno-browser-agent/tests/e2e suno-browser-agent/conftest.py suno-browser-agent/pyproject.toml
git commit -m "test(sp-a): 실제 Suno 수동 E2E 스캐폴드 추가"
```

---

## Plan 7 완료 기준

- [ ] `python -m pytest -q` 전체 통과 (browser·e2e 마커만 skipped, 실제 Suno 접속 0회)
- [ ] `python main.py doctor` 6개 점검 (app_data_dir/output_dir/sqlite/locator_catalog/playwright_browser/profile_dir)
- [ ] `python main.py profile reset --yes`·`python main.py mcp`(복구 실행) 동작
- [ ] 재시작 복구가 SUBMITTING을 재클릭 없이 조사 상태로, 제출 전 상태를 QUEUED로 되돌림
- [ ] 알림이 mask_text를 통과하고 실패를 삼킴
- [ ] 프로덕션 deps 여전히 3개 (신규 의존성 0)
- [ ] 커밋 6개, TDD 아티팩트 `.superpowers/sdd/p7-task-*.txt` 존재

## MVP 인수 기준 대조 (2차 요구사항 §30 조정본)

| 인수 항목 | 충족 |
|---|---|
| AceData Token 없이 실행 | Plan 1~ (외부 API 없음) |
| 표시형 브라우저·전용 프로필·최초 로그인·로그인 감지 | Plan 2 |
| Simple/Custom 입력 자동화·승인·1회 클릭 | Plan 5 |
| 신규 결과 구분·다운로드·Manifest·SHA-256 | Plan 6 |
| SQLite 저장·재시작 복구 | Plan 1, 7 |
| MCP 생성·조회·재개·취소 | Plan 5 |
| 평문 자격증명 0·Cookie 로그 0·CAPTCHA 우회 0·지문 위장 0·HTTP 기본 비활성 | 전 계획 (판별만, stdio 전용) |
| 도메인 커버리지·Contract·E2E 플래그 게이트·실패 진단·공통 Envelope·stdout 순수성 | 전 계획 (173 테스트) |

## 스펙 커버리지 (Plan 7 기준)

| 스펙 요구 | 커버 |
|---|---|
| §22.3 재시작 복구(SUBMITTING 재클릭 금지) | Task 1 |
| §7·§11 원인 예외 마스킹·셀렉터 하드닝 | Task 2 |
| Desktop 알림 대체(승인·개입·완료/실패 토스트) | Task 3, 4 |
| doctor 완성·CLI·graceful shutdown | Task 4 |
| 패키징(§27 최소 정상 구성, 전체 재구성은 후속 명문화) | Task 5 |
| §24.5 실제 Suno E2E(RUN_SUNO_E2E 게이트, 사용자 실행) | Task 6 |
| 후속(전체 src-layout·ProfileLock 핸들 잠금·pytest-timeout) | README 명문화 |
