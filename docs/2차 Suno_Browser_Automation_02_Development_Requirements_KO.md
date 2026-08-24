# Suno Browser Automation 상세 개발 요구사항

- 문서 구분: 상세 개발 요구사항
- 문서 번호: 02
- 버전: v1.0
- 작성일: 2026-07-20
- 대상 제품명(가칭): **MySuno Browser Agent**
- 선행 문서: `Suno_Browser_Automation_01_Product_Planning_KO.md`
- 벤치마킹 저장소: https://github.com/AceDataCloud/SunoMCP
- 기준 구조 확인 커밋: `0473b0ba5d454e2dd1eafdd06828627d06c23774`
- 상태: 구현 착수용 요구사항

---

## 1. 개발 목표

AceDataCloud/SunoMCP의 MCP 도구 구성과 계층 분리 방식을 벤치마킹하여, AceData API 대신 실제 Suno 웹 브라우저를 조작하는 로컬 설치형 자동화 시스템을 개발한다.

핵심 치환 관계는 다음과 같다.

```text
AceDataCloud HTTP API Client
          ↓ 치환
Playwright Suno Browser Driver

AceData 비동기 Task API
          ↓ 치환
로컬 SQLite Job + Suno 화면 상태 감시

AceData API Token
          ↓ 치환
사용자 전용 브라우저 프로필 + 선택적 Windows Credential Manager
```

---

## 2. 기술 기준

## 2.1 권장 기술 스택

MVP의 기준 기술 스택은 다음과 같다.

- Python 3.12 이상
- `mcp` / FastMCP
- Playwright for Python
- Pydantic 2
- SQLite
- SQLModel 또는 SQLAlchemy 2
- asyncio
- structlog 또는 표준 logging
- pytest
- pytest-asyncio
- Playwright Test 또는 pytest 기반 E2E
- PyInstaller 또는 Nuitka
- Windows Credential Manager 연동 패키지 또는 Win32 Credential API
- 선택적 데스크톱 UI: PySide6

### 기술 선택 이유

- AceDataCloud/SunoMCP의 Python/FastMCP 구조를 가장 적은 변형으로 벤치마킹할 수 있다.
- Playwright의 브라우저 Context, Locator, Download, Trace 기능을 직접 사용할 수 있다.
- MCP tool schema를 Pydantic 타입으로 표현하기 쉽다.
- 단일 Windows 실행 파일 또는 설치 패키지로 배포할 수 있다.

### 대체 구현

조직 표준에 따라 .NET 8을 사용할 수 있으나, 다음 계약은 동일하게 유지해야 한다.

- Core와 Tools 분리
- Browser Driver 인터페이스 분리
- Job 상태 머신
- MCP 도구 이름과 입력/출력 Schema
- Credential Store 추상화
- Locator Catalog
- 테스트 단계와 완료 조건

---

## 3. AceDataCloud/SunoMCP 벤치마킹 분석

AceDataCloud/SunoMCP는 다음 구조를 가진다.

```text
core/
  config.py
  server.py
  client.py
  types.py
  exceptions.py
  utils.py

tools/
  audio_tools.py
  lyrics_tools.py
  media_tools.py
  persona_tools.py
  style_tools.py
  task_tools.py
  info_tools.py

prompts/
tests/
main.py
```

본 프로젝트는 해당 구조를 다음과 같이 변환한다.

| AceDataCloud/SunoMCP | 역할 | MySuno Browser Agent |
|---|---|---|
| `core/config.py` | 환경설정 | `core/config.py` + 사용자 설정 저장소 |
| `core/server.py` | FastMCP 서버 | 로컬 FastMCP 서버, stdio 기본 |
| `core/client.py` | AceData HTTP API 호출 | `browser/client.py` Browser Workflow Facade |
| `core/types.py` | 입력 타입 | 화면 기반 Capability 타입과 Domain Enum |
| `core/exceptions.py` | API 예외 | Browser/Login/UI/Captcha/Download 예외 |
| `core/utils.py` | 결과 포맷 | 구조화 결과 DTO와 출력 Formatter |
| `tools/audio_tools.py` | 생성/확장/커버 | Browser Workflow를 호출하는 MCP 도구 |
| `tools/task_tools.py` | 원격 Task 조회 | SQLite Job 상태 조회와 Resume |
| `tools/info_tools.py` | 모델/기능 정보 | 현재 화면에서 탐지한 Capability 반환 |
| `prompts/` | LLM 안내 | Browser Agent 사용 규칙과 승인 흐름 안내 |
| `tests/` | 단위/통합 테스트 | Mock DOM, Browser fixture, 수동 E2E 분리 |
| `main.py` | 진입점 | MCP/desktop/doctor/profile 명령 진입점 |

### 3.1 벤치마킹 시 유지할 원칙

- 기능별 MCP 도구를 독립 함수로 등록한다.
- 입력값은 명시적 타입과 설명을 가진다.
- 모든 생성 작업은 즉시 로컬 Job ID를 반환한다.
- 생성과 상태 조회를 분리한다.
- 실패 유형을 공통 예외로 표준화한다.
- 도구 계층이 Playwright Page를 직접 조작하지 않는다.
- 실제 브라우저 조작은 Browser 계층에만 존재한다.
- 단위 테스트에서는 실제 Suno 계정이 필요하지 않아야 한다.

### 3.2 벤치마킹 시 변경할 원칙

AceData 구현은 문자열 결과를 주로 반환하지만, 본 프로젝트는 MCP 호출 안정성을 위해 구조화 JSON 결과를 기본으로 한다.

```json
{
  "success": true,
  "job_id": "job_01J...",
  "state": "queued",
  "requires_user_action": false,
  "message": "Generation job queued"
}
```

---

## 4. 목표 시스템 구성

```text
┌──────────────────────────────────────────┐
│ Codex / Claude Code / MCP Client         │
└──────────────────┬───────────────────────┘
                   │ stdio MCP
┌──────────────────▼───────────────────────┐
│ MCP Tool Layer                           │
│ audio_tools / task_tools / info_tools    │
└──────────────────┬───────────────────────┘
                   │ Application Commands
┌──────────────────▼───────────────────────┐
│ Application Layer                        │
│ JobService / GenerationService           │
│ SessionService / DownloadService         │
└─────────────┬─────────────────┬──────────┘
              │                 │
┌─────────────▼──────────┐  ┌──▼───────────┐
│ Browser Workflow       │  │ Persistence  │
│ Playwright Driver      │  │ SQLite       │
│ Page Objects           │  │ Manifest     │
│ Locator Catalog        │  │ Audit Log    │
└─────────────┬──────────┘  └──────────────┘
              │
┌─────────────▼────────────────────────────┐
│ Headed Chromium / Edge                   │
│ Persistent Suno Browser Profile          │
└──────────────────────────────────────────┘
```

---

## 5. 권장 저장소 구조

```text
my-suno-browser-agent/
├─ pyproject.toml
├─ README.md
├─ LICENSES/
│  └─ THIRD_PARTY_NOTICES.md
├─ main.py
├─ core/
│  ├─ config.py
│  ├─ server.py
│  ├─ types.py
│  ├─ exceptions.py
│  ├─ result.py
│  ├─ logging.py
│  └─ security.py
├─ application/
│  ├─ job_service.py
│  ├─ generation_service.py
│  ├─ session_service.py
│  ├─ download_service.py
│  ├─ approval_service.py
│  └─ recovery_service.py
├─ browser/
│  ├─ client.py
│  ├─ runtime.py
│  ├─ profile_manager.py
│  ├─ capability_detector.py
│  ├─ locator_catalog.py
│  ├─ diagnostics.py
│  ├─ pages/
│  │  ├─ base_page.py
│  │  ├─ login_page.py
│  │  ├─ create_page.py
│  │  ├─ library_page.py
│  │  └─ song_page.py
│  └─ workflows/
│     ├─ login_workflow.py
│     ├─ generate_workflow.py
│     ├─ custom_generate_workflow.py
│     ├─ result_watch_workflow.py
│     └─ download_workflow.py
├─ tools/
│  ├─ audio_tools.py
│  ├─ task_tools.py
│  ├─ session_tools.py
│  ├─ info_tools.py
│  └─ diagnostic_tools.py
├─ persistence/
│  ├─ database.py
│  ├─ models.py
│  ├─ repositories.py
│  ├─ manifest.py
│  └─ migrations/
├─ credentials/
│  ├─ base.py
│  ├─ windows_credential_manager.py
│  └─ null_store.py
├─ desktop/
│  ├─ app.py
│  ├─ tray.py
│  └─ views/
├─ prompts/
│  ├─ generation_guide.py
│  └─ workflow_examples.py
├─ resources/
│  └─ locators/
│     ├─ suno.default.json
│     └─ schema.json
├─ tests/
│  ├─ unit/
│  ├─ contract/
│  ├─ integration/
│  ├─ e2e/
│  ├─ fixtures/
│  └─ snapshots/
└─ packaging/
   ├─ installer/
   └─ build.ps1
```

---

## 6. 핵심 인터페이스 요구사항

## 6.1 Browser Client

`browser/client.py`는 AceData의 `core/client.py`와 같은 Facade 역할을 하되 HTTP가 아니라 Browser Workflow를 실행한다.

```python
class SunoBrowserClient(Protocol):
    async def ensure_session(self) -> SessionStatus: ...
    async def generate_music(self, request: GenerateMusicRequest) -> JobSubmission: ...
    async def generate_custom_music(self, request: GenerateCustomMusicRequest) -> JobSubmission: ...
    async def get_job(self, job_id: str) -> JobResult: ...
    async def resume_job(self, job_id: str) -> JobResult: ...
    async def cancel_job(self, job_id: str) -> JobResult: ...
    async def download_results(self, job_id: str) -> DownloadResult: ...
```

### 제약

- Tool 함수가 Playwright 객체를 직접 참조하면 안 된다.
- Browser Client는 JobService를 통해 작업 상태를 저장해야 한다.
- 브라우저 프로필 잠금에 실패하면 `BrowserProfileLockedError`를 발생시킨다.
- 하나의 Browser Client 인스턴스에서 동시에 하나의 쓰기 Workflow만 실행한다.

## 6.2 Page Object

각 Page Object는 다음 책임만 가진다.

- 현재 페이지인지 판별
- 화면 요소 조회
- 값 입력
- 버튼 클릭
- 화면 상태를 Domain 값으로 변환

Page Object는 다음 책임을 가지면 안 된다.

- Job DB 직접 수정
- MCP 결과 생성
- Credential 저장
- 작업 재시도 정책 결정
- 장시간 상태 폴링 정책 결정

## 6.3 Workflow

Workflow는 여러 Page Object 동작을 결합하고 작업 상태를 전환한다.

예시:

```python
class GenerateWorkflow:
    async def run(self, job: Job) -> JobResult:
        await self.session.ensure_logged_in(job)
        await self.create_page.open()
        await self.create_page.capture_baseline()
        await self.create_page.fill_request(job.request)
        await self.approval.wait_if_required(job)
        await self.create_page.submit_once()
        result = await self.result_watch.wait_for_new_results(job)
        return await self.download.download(job, result)
```

---

## 7. 설정 요구사항

## 7.1 설정 모델

```python
class Settings(BaseSettings):
    app_data_dir: Path
    output_dir: Path
    browser_channel: Literal["chromium", "msedge"]
    browser_headless: bool = False
    require_approval_before_create: bool = True
    max_concurrent_jobs: int = 1
    navigation_timeout_seconds: int = 60
    generation_timeout_seconds: int = 900
    download_timeout_seconds: int = 180
    diagnostic_screenshot_on_failure: bool = True
    mcp_transport: Literal["stdio", "http"] = "stdio"
    mcp_http_host: str = "127.0.0.1"
```

### 필수 검증

- `browser_headless=True`는 MVP에서 거부한다.
- `max_concurrent_jobs`는 MVP에서 1만 허용한다.
- HTTP transport 사용 시 `127.0.0.1` 이외의 바인딩은 명시적 고급 설정 없이는 거부한다.
- 출력 경로와 Browser Profile 경로는 쓰기 가능 여부를 검사한다.

---

## 8. 인증과 브라우저 프로필 요구사항

## 8.1 기본 로그인 방식

- Playwright Persistent Context를 사용한다.
- 전용 User Data Directory를 사용한다.
- 사용자의 일반 Chrome/Edge 프로필을 직접 열지 않는다.
- 최초 로그인은 표시형 브라우저에서 사용자가 직접 수행한다.
- 로그인 완료 여부는 Suno Create 또는 Library 화면의 식별 요소로 판정한다.

기본 경로 예시:

```text
%LOCALAPPDATA%\MySunoBrowserAgent\BrowserProfile
```

## 8.2 ID·Password 저장

선택 기능으로 다음 요구사항을 적용한다.

- Suno가 직접 ID·Password 로그인을 실제로 제공할 때만 활성화한다.
- SSO 공급자의 범용 비밀번호 저장을 기본적으로 지원하지 않는다.
- 저장소 인터페이스는 `CredentialStore`로 추상화한다.
- Windows Credential Manager를 기본 구현으로 사용한다.
- 로그와 예외 메시지에 ID 전체와 비밀번호를 출력하지 않는다.
- Credential 입력 UI는 OS 보안 입력 컨트롤을 사용하고 클립보드 복사를 기본 차단한다.
- Credential 삭제 기능을 제공한다.

```python
class CredentialStore(Protocol):
    def save(self, key: str, username: str, secret: str) -> None: ...
    def load(self, key: str) -> Credential | None: ...
    def delete(self, key: str) -> None: ...
```

## 8.3 세션 만료

- 세션 만료 감지 시 Job을 실패시키지 않고 `USER_ACTION_REQUIRED`로 전환한다.
- 브라우저를 사용자 앞에 표시한다.
- 사용자가 로그인 완료 후 `resume`을 누르거나 자동 감지되면 원래 단계로 복귀한다.
- 재로그인 중 Create가 중복 제출되지 않도록 Submit 상태를 영속 저장한다.

---

## 9. CAPTCHA와 사용자 개입 요구사항

### 9.1 탐지

다음 신호 중 하나 이상을 사용하여 사용자 개입 필요 상태를 탐지한다.

- CAPTCHA 관련 iframe 또는 접근성 이름
- `verify`, `challenge`, `human` 등의 검증 화면 텍스트
- 예상하지 않은 SSO 또는 인증 화면
- Create 화면의 필수 요소가 없고 인증 관련 요소가 존재
- 사용자가 수동 개입 버튼을 누름

### 9.2 처리

- 상태를 `USER_ACTION_REQUIRED`로 저장한다.
- `reason`에 `captcha`, `login`, `terms`, `unknown_dialog` 중 하나를 기록한다.
- MCP 호출에는 `requires_user_action=true`를 반환한다.
- Desktop UI와 Windows Notification을 표시한다.
- 자동 클릭, CAPTCHA Solver, 지문 회피를 수행하지 않는다.
- 사용자 조치 완료 후 화면 상태를 재검증하고 Workflow를 재개한다.

---

## 10. Locator Catalog 요구사항

Locator는 코드에 직접 하드코딩하지 않고 버전 관리되는 Catalog에서 불러온다.

```json
{
  "catalog_version": "2026.07.1",
  "pages": {
    "create": {
      "prompt_input": [
        {"by": "role", "role": "textbox", "name": "Song Description"},
        {"by": "placeholder", "value": "Describe your song"}
      ],
      "create_button": [
        {"by": "role", "role": "button", "name": "Create"}
      ]
    }
  }
}
```

### Locator 우선순위

1. `get_by_role`
2. `get_by_label`
3. `get_by_placeholder`
4. 안정적인 `data-*` 속성
5. 사용자에게 보이는 텍스트
6. 제한적인 CSS
7. XPath는 최후 수단

### Locator 실행 규칙

- 첫 번째 Locator가 실패하면 순서대로 대체 Locator를 시도한다.
- 둘 이상의 요소가 매치되면 즉시 클릭하지 않고 Ambiguous 오류로 처리한다.
- Locator 실패 시 이름, 페이지 URL, 매치 개수만 기록한다.
- 입력값과 Cookie는 Locator 로그에 기록하지 않는다.

---

## 11. Capability 탐지 요구사항

Suno 모델명과 옵션은 화면 변경 가능성이 있으므로 고정 Enum만 신뢰하지 않는다.

### 11.1 원칙

- 실제 UI에서 선택 가능한 모델과 기능을 탐지한다.
- `suno_list_capabilities` 도구로 탐지 결과를 반환한다.
- 요청된 옵션이 현재 화면에 없으면 명시적으로 `UnsupportedCapabilityError`를 반환한다.
- 모델 기본값은 `latest_available` 개념을 지원한다.

### 11.2 Capability 예시

```json
{
  "models": ["v4.5", "v5"],
  "modes": ["simple", "custom"],
  "options": {
    "instrumental": true,
    "negative_style": false,
    "vocal_gender": false
  },
  "detected_at": "2026-07-20T21:00:00+09:00",
  "catalog_version": "2026.07.1"
}
```

---

## 12. Job Domain 요구사항

## 12.1 Job 상태

```python
class JobState(str, Enum):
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
```

## 12.2 Job 필수 필드

- `id`
- `type`
- `state`
- `request_json`
- `created_at`
- `updated_at`
- `started_at`
- `completed_at`
- `current_step`
- `requires_user_action`
- `user_action_reason`
- `approval_required`
- `approved_at`
- `submit_attempted_at`
- `submit_confirmed`
- `baseline_snapshot_json`
- `result_json`
- `error_code`
- `error_message`
- `retry_count`
- `app_version`
- `locator_catalog_version`

## 12.3 상태 전환 규칙

- 상태 변경은 `JobService.transition()` 한 곳에서만 수행한다.
- 허용되지 않은 상태 전환은 예외로 처리한다.
- `SUBMITTING` 진입 전에 DB Commit을 완료한다.
- Create 클릭 직후 `submit_attempted_at`을 기록한다.
- 신규 결과 카드 또는 생성 중 표시가 확인되면 `submit_confirmed=true`로 기록한다.
- `submit_confirmed=true`인 Job은 애플리케이션 재시작 후 Create를 다시 클릭하지 않는다.

---

## 13. 중복 생성 방지 요구사항

Suno 크레딧 중복 소모를 막기 위해 Idempotency Guard를 구현한다.

### 필수 규칙

- 동일 Job에서 Create 클릭은 최대 1회가 기본이다.
- 클릭 응답이 불명확하더라도 화면 기준점과 신규 카드 상태를 먼저 조사한다.
- `submit_attempted_at`이 있고 `submit_confirmed`가 불명확한 경우 자동 재클릭하지 않는다.
- 해당 상태는 `USER_ACTION_REQUIRED` 또는 `FAILED_SUBMIT_UNKNOWN`으로 전환한다.
- 사용자가 명시적으로 재제출을 승인해야 두 번째 클릭이 가능하다.

---

## 14. 생성 Workflow 요구사항

## 14.1 일반 생성

1. Browser Profile Lock 획득
2. 브라우저 실행 또는 기존 Context 재사용
3. 로그인 상태 확인
4. Create 화면 이동
5. 현재 결과 카드 기준점 저장
6. Simple 또는 Inspiration Mode 선택
7. Prompt 입력
8. Instrumental 및 화면 지원 옵션 적용
9. 입력값 검증
10. 승인 정책 처리
11. Job 상태를 `SUBMITTING`으로 저장
12. Create 1회 클릭
13. 제출 확인
14. 신규 결과 카드 감시
15. 완료 상태 감시
16. 결과 메타데이터 수집
17. 다운로드
18. Manifest 저장
19. `COMPLETED`

## 14.2 Custom 생성

일반 생성 흐름에 다음을 추가한다.

- Custom Mode 선택
- 제목 입력
- 가사 입력
- 스타일 입력
- Instrumental일 때 가사 입력 정책 적용
- 입력 길이 제한 또는 UI Validation 메시지 감지
- 지원되는 고급 옵션만 적용

## 14.3 입력 검증

- Prompt, Title, Lyrics, Style의 최대 길이는 UI가 제공하는 Validation을 우선 따른다.
- 입력 후 실제 Textbox 값을 다시 읽어 요청값과 비교한다.
- 입력값이 잘렸으면 Create를 실행하지 않는다.
- 줄바꿈과 Unicode가 보존되는지 검증한다.

---

## 15. 결과 탐지 요구사항

### 15.1 기준점 방식

작업 시작 전에 다음 중 가능한 값을 저장한다.

- 현재 보이는 곡 카드 ID 목록
- 현재 카드 개수
- 최신 카드 제목과 생성 시각
- 현재 Library URL

Create 후 신규 카드 또는 상태 변경분만 해당 Job 결과로 간주한다.

### 15.2 완료 판정

다음 중 화면에서 안정적으로 확인 가능한 조건을 조합한다.

- 카드의 generating/queued 표시가 사라짐
- 재생 버튼 활성화
- 다운로드 메뉴 활성화
- 곡 상세 화면의 완성 상태
- 신규 곡 URL 또는 곡 ID 확보

미리듣기 재생이 가능하다는 이유만으로 완료 처리하지 않는다.

### 15.3 다중 결과

- 한 번의 생성으로 여러 결과가 생성될 수 있다.
- `result_items` 배열에 모두 기록한다.
- MVP 기본 정책은 모든 결과 다운로드다.
- 다운로드 실패는 결과 항목별로 기록한다.
- 최소 한 개 결과가 성공하더라도 일부 실패가 있으면 `completed_with_warnings`를 결과 필드에 표시한다.

---

## 16. 다운로드 요구사항

### 16.1 다운로드 방식

- 브라우저의 공식 Download 메뉴와 Playwright Download 이벤트를 사용한다.
- 화면에 다운로드 기능이 없으면 내부 CDN URL을 임의 추출하지 않는다.
- 파일 이름 충돌 시 안전한 suffix를 추가한다.
- 다운로드 중 임시 파일과 완료 파일을 구분한다.

### 16.2 파일 검증

- 파일 존재 확인
- 파일 크기 0 초과
- MIME 또는 확장자 기본 검증
- SHA-256 계산
- 작업 Manifest 생성

### 16.3 출력 구조

```text
Output/
└─ 2026-07-20_job_01J.../
   ├─ manifest.json
   ├─ request.json
   ├─ result-01.mp3
   ├─ result-02.mp3
   ├─ lyrics.txt
   └─ diagnostics/
      └─ failure.png
```

### 16.4 Manifest 예시

```json
{
  "job_id": "job_01J...",
  "job_type": "custom_generate",
  "generated_at": "2026-07-20T21:15:00+09:00",
  "approved_at": "2026-07-20T21:10:12+09:00",
  "account_profile": "personal-suno",
  "subscription_label": "Premier",
  "request": {
    "title": "여름 저녁",
    "style": "warm acoustic folk",
    "instrumental": false
  },
  "results": [
    {
      "suno_id": "detected-id",
      "page_url": "https://suno.com/song/...",
      "file": "result-01.mp3",
      "size": 1234567,
      "sha256": "..."
    }
  ],
  "app_version": "1.0.0",
  "locator_catalog_version": "2026.07.1"
}
```

---

## 17. MCP 도구 요구사항

## 17.1 MVP 도구 목록

### `suno_generate_music`

입력:

- `prompt: str`
- `instrumental: bool = false`
- `model: str | null`
- `require_approval: bool | null`
- `download: bool = true`

반환:

- 로컬 Job ID
- 초기 상태
- 사용자 조치 필요 여부

### `suno_generate_custom_music`

입력:

- `title: str`
- `lyrics: str`
- `style: str`
- `instrumental: bool = false`
- `model: str | null`
- `require_approval: bool | null`
- `download: bool = true`

### `suno_get_task`

입력:

- `job_id: str`

반환:

- 현재 상태
- 현재 단계
- 사용자 개입 여부
- 결과 목록
- 파일 경로
- 오류 정보

### `suno_list_tasks`

입력:

- `state: str | null`
- `limit: int = 20`

### `suno_resume_task`

입력:

- `job_id: str`

사용자 로그인 또는 CAPTCHA 완료 후 재개한다.

### `suno_cancel_task`

아직 Create가 제출되지 않은 작업은 취소한다. 이미 생성 제출된 작업은 로컬 추적만 중단할 수 있으며, Suno 생성 자체가 취소되는 것으로 표현하면 안 된다.

### `suno_get_session_status`

반환:

- 브라우저 실행 여부
- 로그인 추정 상태
- 사용자 조치 필요 여부
- Profile Lock 여부

### `suno_open_browser`

로그인 또는 수동 조작을 위해 브라우저를 표시한다.

### `suno_list_capabilities`

현재 UI에서 탐지된 모델, 모드, 옵션을 반환한다.

## 17.2 MCP 출력 규칙

모든 Tool은 다음 공통 Envelope를 사용한다.

```json
{
  "success": true,
  "tool": "suno_get_task",
  "data": {},
  "error": null,
  "requires_user_action": false,
  "user_action": null
}
```

오류 예시:

```json
{
  "success": false,
  "tool": "suno_generate_music",
  "data": {"job_id": "job_01J..."},
  "error": {
    "code": "CAPTCHA_REQUIRED",
    "message": "Complete the verification in the opened Suno browser."
  },
  "requires_user_action": true,
  "user_action": {
    "type": "captcha",
    "resume_tool": "suno_resume_task"
  }
}
```

---

## 18. 로컬 MCP 서버 요구사항

### 18.1 stdio

- MVP 기본 transport
- 로그는 stdout이 아니라 stderr 또는 파일로 출력한다.
- stdout에는 MCP 프로토콜 외의 배너를 출력하지 않는다.
- 실행 중 브라우저 UI는 별도 프로세스 또는 동일 사용자 세션에서 표시한다.

### 18.2 HTTP

후속 버전에서만 지원한다.

- 기본 bind: `127.0.0.1`
- 임의 원격 접속 비활성화
- 로컬 Bearer token 요구
- CORS 제한
- Health endpoint는 민감 정보를 반환하지 않음

---

## 19. Desktop UI 요구사항

MVP에서는 최소한의 제어 UI를 제공한다.

### 필수 화면

- Home: 로그인 상태와 브라우저 열기
- Jobs: 작업 목록과 상태
- Job Detail: 입력, 단계, 승인, 재개, 결과
- Settings: 출력 경로, 승인 정책, 브라우저 설정
- Diagnostics: 실패 자료 보기와 내보내기

### 필수 사용자 액션

- 브라우저 열기
- 로그인 완료 확인
- 생성 승인
- 작업 재개
- 작업 취소
- 결과 폴더 열기
- 브라우저 프로필 초기화
- 저장 Credential 삭제

---

## 20. 예외 모델 요구사항

```text
SunoBrowserError
├─ ConfigurationError
├─ BrowserLaunchError
├─ BrowserProfileLockedError
├─ NavigationError
├─ LoginRequiredError
├─ CaptchaRequiredError
├─ UserApprovalRequiredError
├─ LocatorNotFoundError
├─ LocatorAmbiguousError
├─ UnsupportedCapabilityError
├─ InputValidationError
├─ SubmitStateUnknownError
├─ GenerationTimeoutError
├─ ResultDetectionError
├─ DownloadError
├─ CredentialStoreError
└─ PersistenceError
```

### 오류 코드 규칙

- 대문자 Snake Case
- 사용자가 조치할 수 있는지 명확히 구분
- 내부 Stack Trace는 MCP 응답에 노출하지 않음
- Job에는 상세 진단 ID를 기록

---

## 21. Logging과 진단 요구사항

### 21.1 구조화 로그 필드

- timestamp
- level
- job_id
- workflow
- step
- state_before
- state_after
- locator_name
- duration_ms
- error_code
- diagnostic_id

### 21.2 기록 금지 정보

- 비밀번호
- Cookie
- Authorization Header
- 세션 토큰
- 전체 Browser Storage State
- SSO 인증 코드
- 사용자가 입력한 가사 전문은 기본 로그에서 제외

### 21.3 실패 진단

UI 자동화 실패 시 다음 자료를 생성한다.

- 현재 URL에서 Query 민감 값 제거
- 현재 단계
- Screenshot
- Playwright Trace(고급 진단 설정 시)
- 제한적으로 정리한 접근성 Snapshot
- 사용한 Locator Catalog 버전
- 애플리케이션 버전

진단 패키지 내보내기 전 민감정보 마스킹을 수행한다.

---

## 22. Persistence 요구사항

### 22.1 SQLite

테이블 예시:

- `jobs`
- `job_events`
- `result_items`
- `downloads`
- `approvals`
- `capability_snapshots`
- `app_settings`

### 22.2 이벤트 로그

모든 상태 전환을 `job_events`에 Append-only로 기록한다.

```text
job_id / sequence / occurred_at / event_type / old_state / new_state / payload_json
```

### 22.3 복구

애플리케이션 시작 시 다음 상태의 작업을 복구 대상으로 조회한다.

- `SUBMITTING`
- `WAITING_FOR_GENERATION`
- `RESULT_DETECTED`
- `DOWNLOADING`
- `USER_ACTION_REQUIRED`

`SUBMITTING` 작업은 자동 재클릭하지 않고 화면을 조사하여 제출 여부를 확인한다.

---

## 23. 동시성 요구사항

- Browser Profile당 쓰기 작업은 1개만 허용한다.
- Process 간 Mutex 또는 File Lock을 사용한다.
- MCP에서 여러 요청이 들어오면 FIFO Queue에 저장한다.
- 조회 Tool은 쓰기 Workflow를 방해하지 않는 범위에서 허용한다.
- Desktop UI와 MCP가 동일 Job을 동시에 Resume하지 못하도록 낙관적 Lock 또는 Version 필드를 사용한다.

---

## 24. 테스트 요구사항

## 24.1 TDD 원칙

기능 구현 순서는 다음을 따른다.

1. Domain State Machine 테스트
2. Job Repository 테스트
3. Locator Catalog 파서 테스트
4. Page Object 계약 테스트
5. Workflow 테스트(Mock Page)
6. MCP Tool 테스트(Mock Client)
7. 브라우저 Fixture 통합 테스트
8. 실제 Suno 수동 E2E

## 24.2 단위 테스트

실제 브라우저와 계정 없이 실행되어야 한다.

필수 테스트:

- 허용/비허용 Job 상태 전환
- 중복 Submit 방지
- Credential 마스킹
- Locator fallback
- Ambiguous Locator 처리
- Capability 지원 여부 검증
- Manifest 생성
- 파일 해시 계산
- 공통 MCP Envelope
- 예외 코드 매핑

## 24.3 Contract 테스트

Suno UI를 모사한 로컬 HTML Fixture를 사용한다.

Fixture 예시:

- 로그인 상태 Create 화면
- 로그아웃 화면
- CAPTCHA 화면
- Simple Mode
- Custom Mode
- 생성 중 카드
- 완료된 결과 카드
- 다운로드 메뉴
- UI 레이블 변경 Variant

Contract 테스트는 실제 Suno HTML 전체를 저장하지 않고 필요한 최소 구조만 자체 작성한다.

## 24.4 Integration 테스트

- 실제 Chromium 실행
- Persistent Context 생성
- 로컬 Fixture 페이지 조작
- Download 이벤트
- Browser Profile Lock
- 앱 재시작 후 Job 복구
- MCP stdio round-trip

## 24.5 실제 Suno E2E

환경변수 또는 명시적 옵션이 있을 때만 실행한다.

```text
RUN_SUNO_E2E=1
```

원칙:

- CI에서 자동 실행하지 않는다.
- 실제 크레딧을 사용할 수 있음을 실행 전에 경고한다.
- 사용자가 브라우저 앞에 있는 상태에서 수행한다.
- CAPTCHA가 나오면 테스트를 실패 처리하지 않고 Manual Step으로 전환한다.
- 테스트 곡 생성 횟수를 최소화한다.
- 실제 계정 자격증명을 Test Code에 저장하지 않는다.

---

## 25. 보안 요구사항

- Credential은 Windows Credential Manager 또는 Persistent Browser Session으로만 관리한다.
- Browser Profile 디렉터리는 현재 사용자 전용 ACL을 설정한다.
- SQLite에 비밀번호, Cookie, 토큰을 저장하지 않는다.
- 진단 파일은 사용자 요청 없이 외부 전송하지 않는다.
- 자동 업데이트를 구현할 경우 서명된 패키지만 허용한다.
- 실행 파일 Code Signing을 권장한다.
- MCP HTTP 서버는 원격 노출하지 않는다.
- 로컬 명령 실행 기능을 MCP에 제공하지 않는다.
- Tool 입력으로 임의 JavaScript 또는 CSS Selector를 받지 않는다.
- 외부 URL로 무제한 이동하는 Tool을 제공하지 않는다.

---

## 26. 라이선스와 제3자 소스 요구사항

- AceDataCloud/SunoMCP는 MIT 라이선스 표시가 있으므로 실제 코드를 복사하거나 파생할 경우 해당 라이선스와 Copyright Notice를 보존한다.
- 구조와 아이디어만 벤치마킹하고 코드를 새로 작성하는 것을 우선한다.
- `AceDataCloud`, `AceData`, 해당 로고를 제품명이나 UI에 사용하지 않는다.
- Suno의 상표와 로고 사용은 최소화하고 비공식 도구임을 명시한다.
- README에 다음 취지의 고지를 포함한다.

```text
This project is an independent browser automation tool and is not affiliated with or endorsed by Suno or AceDataCloud.
```

- 사용자는 본인 계정과 본인 구독만 사용해야 함을 명시한다.
- CAPTCHA 우회 또는 계정 제한 회피 기능을 포함하지 않는다.

---

## 27. 패키징과 설치 요구사항

### 27.1 설치 프로그램

- Windows x64 설치 패키지
- 사용자 단위 설치 기본
- 설치 시 관리자 권한 불필요를 목표
- Playwright Browser 설치 또는 사전 번들 정책 명확화
- 앱 데이터와 실행 파일 분리
- 제거 시 Browser Profile과 생성 결과 삭제 여부를 사용자에게 확인

### 27.2 데이터 경로

```text
%LOCALAPPDATA%\MySunoBrowserAgent\
  config/
  db/
  BrowserProfile/
  logs/
  diagnostics/

%USERPROFILE%\Music\MySuno\
  generated results
```

### 27.3 명령 진입점

```text
my-suno-agent mcp
my-suno-agent desktop
my-suno-agent browser open
my-suno-agent profile reset
my-suno-agent doctor
my-suno-agent version
```

`mcp` 명령의 stdout에는 MCP 프로토콜 외의 내용을 출력하지 않는다.

---

## 28. Doctor 기능 요구사항

`my-suno-agent doctor`는 생성 작업 없이 다음을 검사한다.

- Python/runtime 또는 번들 버전
- Playwright Browser 설치
- Browser Profile 경로 권한
- 출력 경로 권한
- SQLite 연결
- Credential Manager 접근
- Suno 홈페이지 접근 가능 여부
- 로그인 상태 추정
- Locator Catalog 유효성
- MCP stdio 기동 가능 여부

민감정보를 출력하지 않는다.

---

## 29. 개발 단계와 산출물

## Phase 0. Repository Bootstrap

산출물:

- 프로젝트 구조
- 코드 품질 설정
- 기본 FastMCP 서버
- 공통 Result Envelope
- CI 단위 테스트

완료 기준:

- MCP `suno_get_session_status` Mock 응답 성공
- pytest 전체 성공

## Phase 1. Browser Foundation

산출물:

- Persistent Browser Context
- Profile Lock
- Locator Catalog
- Login 상태 감지
- UserActionRequired 처리

완료 기준:

- 로컬 Fixture에서 Login/Logout/CAPTCHA 상태 구분
- 브라우저 재시작 후 Profile 재사용

## Phase 2. Generate Workflow

산출물:

- Simple Generate
- Custom Generate
- Approval
- Idempotency Guard
- Job 상태 머신

완료 기준:

- Fixture에서 Create 1회만 실행
- 앱 재시작 후 중복 Create 없음

## Phase 3. Result and Download

산출물:

- 신규 결과 탐지
- 완료 판정
- 다중 결과
- Download
- Manifest

완료 기준:

- Fixture 다운로드 성공
- SHA-256 및 Manifest 검증

## Phase 4. MCP and Desktop

산출물:

- 전체 MVP MCP Tools
- 최소 Desktop UI
- 알림
- Resume/Cancel

완료 기준:

- Codex에서 생성 Job 요청과 상태 조회 가능
- 사용자 개입 후 Resume 가능

## Phase 5. Real Suno Validation

산출물:

- 실제 계정 수동 E2E 결과
- Locator Catalog 초기 버전
- 실패 진단
- 설치 패키지

완료 기준:

- 사용자 승인형 생성 성공
- 결과 다운로드와 Manifest 성공
- CAPTCHA 발생 시 자동 우회 없이 정상 중단/재개

---

## 30. MVP 인수 기준

### 기능

- [ ] 외부 AceData API Token 없이 실행된다.
- [ ] 실제 표시형 브라우저를 실행한다.
- [ ] 사용자 전용 Browser Profile을 사용한다.
- [ ] 사용자가 최초 로그인할 수 있다.
- [ ] 로그인 상태를 감지한다.
- [ ] Simple 음악 생성 입력을 자동화한다.
- [ ] Custom 제목·가사·스타일 입력을 자동화한다.
- [ ] Create 전 사용자 승인 모드를 제공한다.
- [ ] Create 중복 클릭을 방지한다.
- [ ] 신규 결과를 기존 결과와 구분한다.
- [ ] 완료된 결과를 다운로드한다.
- [ ] 작업별 Manifest와 SHA-256을 저장한다.
- [ ] 작업 상태를 SQLite에 저장한다.
- [ ] 앱 재시작 후 진행 작업을 복구한다.
- [ ] MCP에서 생성·조회·재개·취소가 가능하다.

### 보안

- [ ] 비밀번호가 평문 파일에 저장되지 않는다.
- [ ] Cookie와 토큰이 로그에 출력되지 않는다.
- [ ] CAPTCHA 자동 해결 기능이 없다.
- [ ] 프록시 회전 또는 브라우저 지문 위장 기능이 없다.
- [ ] HTTP MCP는 기본 비활성화된다.
- [ ] Browser Profile은 현재 사용자 전용 권한을 가진다.

### 품질

- [ ] 핵심 Domain 단위 테스트 커버리지 80% 이상
- [ ] Locator와 Workflow Contract 테스트 존재
- [ ] 실제 Suno E2E는 명시적 플래그로만 실행
- [ ] 실패 시 Screenshot과 Diagnostic ID 생성
- [ ] 모든 Tool이 공통 JSON Envelope를 반환
- [ ] stdout 로그가 MCP 프로토콜을 오염시키지 않음

---

## 31. 후속 기능 요구사항

MVP 완료 후 다음 순서로 확장한다.

1. Extend
2. Cover/Remix
3. 결과 선택 UI
4. 기존 곡 검색과 선택
5. 업로드 기반 작업
6. Persona
7. Stem/Remaster
8. 로컬 HTTP MCP
9. 공식 Suno API Provider

각 기능은 별도 Workflow와 Page Object로 구현하고 기존 Generate Workflow에 조건문으로 누적하지 않는다.

---

## 32. 개발자 구현 원칙 요약

1. Tool은 브라우저를 직접 조작하지 않는다.
2. Page Object는 DB를 직접 수정하지 않는다.
3. Workflow가 상태 전환을 조율한다.
4. 모든 생성은 Job으로 먼저 영속화한다.
5. Create 클릭은 중복되지 않아야 한다.
6. CAPTCHA와 재인증은 사용자에게 넘긴다.
7. Locator는 중앙 Catalog에서 관리한다.
8. 실제 UI Capability를 탐지한다.
9. 다운로드 완료 전 Job을 완료 처리하지 않는다.
10. Cookie, 토큰, 비밀번호를 로그에 남기지 않는다.
11. 실제 Suno E2E는 CI에서 자동 실행하지 않는다.
12. AceData API와 비공개 Suno API에 의존하지 않는다.

---

## 33. 개발 시작 시 첫 번째 작업 목록

1. 저장소 생성 및 Python/FastMCP 프로젝트 초기화
2. AceDataCloud/SunoMCP의 MIT Notice 검토 및 Third Party Notice 작성
3. Domain 모델과 Job 상태 머신 테스트 작성
4. SQLite Repository와 이벤트 로그 구현
5. Playwright Persistent Context PoC
6. 전용 Browser Profile Lock 구현
7. 로컬 Fixture 기반 Login/Create Page Object 테스트
8. Locator Catalog Schema 구현
9. `suno_get_session_status` MCP Tool 구현
10. Simple Generate Workflow의 사용자 승인 전 단계까지 구현
11. Create Idempotency Guard 구현
12. Result Detection Fixture 구현
13. Download 및 Manifest 구현
14. 실제 Suno 계정으로 수동 E2E 수행
15. Locator Catalog 초기 버전 고정

