# SP-A: MySuno Browser Agent 설계 문서

- 문서 구분: 승인된 설계 스펙 (브레인스토밍 결과)
- 작성일: 2026-07-20
- 상태: 사용자 승인 완료, 구현 계획(writing-plans) 대기
- 선행 문서:
  - `docs/1차 AI_Music_Factory_기획서.md`
  - `docs/1차 AI_Music_Factory_개발_상세_요구사항.md`
  - `docs/2차 Suno_Browser_Automation_01_Product_Planning_KO.md` (이하 "2차 기획서")
  - `docs/2차 Suno_Browser_Automation_02_Development_Requirements_KO.md` (이하 "2차 요구사항")
- 디자인 참조: `design-md/awesome-design-md/figma/DESIGN.md`
- 벤치마킹: https://github.com/AceDataCloud/SunoMCP (MIT, 커밋 `0473b0b`)

---

## 1. 개요

사용자 본인의 Suno 유료 계정을 표시형(Headed) 브라우저로 조작하여 음악 생성을
자동화하는 Windows 로컬 프로그램. AceData API·비공개 Suno API를 사용하지 않고,
SunoMCP의 계층 구조(core/tools 분리, Job 상태 머신, MCP 도구)만 벤치마킹하며
코드는 새로 작성한다.

**1차 의도 관통 지점**: 본 에이전트의 MCP 도구 계약이 1차 AI Music Factory의
"Generation Orchestrator → Suno MCP Worker" 인터페이스를 치환한다. SP-B(기획·
가사 레이어)가 완성되기 전까지는 Claude Code/Codex가 Theme Bible·Track
Blueprint·가사를 생성하여 본 에이전트의 MCP 도구를 직접 호출한다. 즉
"LLM이 기획하고 Suno가 생성한다"는 1차의 핵심 구조는 유지하되, 생성 실행
경로만 MCP 중개 API에서 사용자 브라우저로 바뀐다.

## 2. 브레인스토밍 확정 사항

| 항목 | 결정 |
|---|---|
| 전체 목표 | 1차 AI Music Factory 플랫폼 전체를 Browser Provider 기반으로 재설계 |
| 분해 | SP-A(브라우저 에이전트) → SP-B(기획·가사) → SP-C(자산·믹싱) → SP-D(Voice 분석) → SP-E(검토·운영 UI) |
| 이번 스펙 | SP-A만. 다른 SP는 각자 스펙 → 계획 → 구현 사이클로 진행 |
| 기술 스택 | Python 3.12+, FastMCP, Playwright, SQLite, Pydantic 2, asyncio |
| MVP 인터페이스 | stdio MCP + CLI + Windows 토스트 알림. 데스크톱 UI 없음 |
| 프로세스 모델 | 단일 프로세스(MCP 서버가 브라우저·큐·DB 소유) + SQLite 재시작 복구 |
| 코드 위치 | 본 저장소 하위 `suno-browser-agent/` (모노레포, SP-B~E도 형제 디렉터리) |
| 개발 방법론 | superpowers:test-driven-development 스킬(RED→GREEN→REFACTOR) |
| 디자인 계약 | DESIGN.md를 플랫폼 UI 표준으로 채택, 다크/라이트 테마. GUI가 생기는 후속 단계부터 적용 |

## 3. 범위

### 3.1 MVP 포함

- 전용 브라우저 프로필 생성·잠금, 최초 사용자 수동 로그인, 세션 감지
- Simple 생성 + Custom 생성(제목·가사·스타일·Instrumental·모델)
- 생성 전 사용자 승인(기본 켜짐), `suno_approve_task`로 승인
- Job 상태 머신·FIFO 큐(동시 1개), 취소·재개·재시작 복구
- Create 중복 클릭 방지(Idempotency Guard), 제출 불확실 상태 처리
- 결과 카드 기준점(baseline) 탐지, 다중 결과 전체 다운로드
- SHA-256, 작업별 JSON Manifest, 출력 폴더 구조
- Capability 탐지(`suno_list_capabilities`), Locator Catalog(JSON, 버전 관리)
- 실패 진단(스크린샷·마스킹된 URL·Locator 이름·diagnostic_id)
- CLI: `mcp` / `browser open` / `profile reset` / `doctor` / `version`
- Windows 토스트 알림(승인 요청, 사용자 개입 필요, 완료/실패)

### 3.2 MVP 제외

- 데스크톱 UI(후속 하위 프로젝트), HTTP MCP transport
- Extend / Cover / Persona / Stem / Remaster / 업로드 기반 작업
- CAPTCHA 자동 해결, 브라우저 지문 위장, 프록시 회전(영구 제외)
- 다중 계정·다중 브라우저 프로필, Headless 모드
- AceData API·비공개 Suno API 호출(영구 제외)

## 4. 아키텍처

### 4.1 프로세스 모델

단일 프로세스. Claude Code/Codex가 stdio로 MCP 서버를 기동하면 서버가
Playwright 브라우저·작업 큐·SQLite를 모두 소유한다. 클라이언트 종료 시
브라우저도 종료되지만 모든 상태가 SQLite에 있어 재시작 시 복구된다
(2차 요구사항 §22.3). `SunoBrowserClient`를 Protocol로 분리하여 향후 데몬
분리가 필요해지면 IPC 구현으로 교체할 수 있는 여지를 남긴다.

### 4.2 디렉터리 구조

```text
suno-browser-agent/
├─ pyproject.toml
├─ main.py                  # 개발용 런처 (src/를 경로에 넣고 cli로 위임)
├─ LICENSES/THIRD_PARTY_NOTICES.md   # SunoMCP MIT 고지
├─ tests/                   # unit / contract / integration / e2e / fixtures / snapshots
└─ src/suno_browser_agent/  # 단일 최상위 패키지 (site-packages 이름 충돌 방지)
   ├─ cli.py                # mcp / browser / profile / doctor / version 진입점
   ├─ core/                 # config, server(FastMCP), types, exceptions,
   │                        # result(공통 Envelope), logging, security(마스킹)
   ├─ application/          # job_service(상태 전환 단일 지점), generation_service,
   │                        # session_service, download_service, approval_service,
   │                        # recovery_service
   ├─ browser/
   │  ├─ client.py          # SunoBrowserClient Facade (Protocol)
   │  ├─ runtime.py         # Persistent Context, Profile Lock
   │  ├─ profile_manager.py
   │  ├─ capability_detector.py
   │  ├─ locator_catalog.py # resources/locators/*.json 로드, fallback 실행
   │  ├─ diagnostics.py
   │  ├─ pages/             # base, login, create, library, song
   │  └─ workflows/         # login, generate, custom_generate, result_watch, download
   ├─ tools/                # audio_tools, task_tools, session_tools,
   │                        # info_tools, diagnostic_tools
   ├─ persistence/          # database, models, repositories, manifest, migrations/
   ├─ credentials/          # CredentialStore 추상화, windows_credential_manager, null_store
   ├─ notifications/        # Windows 토스트
   ├─ prompts/              # 에이전트용 사용 규칙·승인 흐름 안내
   └─ resources/locators/   # suno.default.json + schema.json
```

### 4.3 계층 규칙

- 의존 방향: `tools → application → browser·persistence` 단방향
- Tool은 Playwright 객체를 직접 참조하지 않는다
- Page Object는 화면 판별·조회·입력·클릭만 담당하고 DB를 만지지 않는다
- Workflow가 Page Object를 조합하고 상태 전환을 조율한다
- 상태 변경은 `JobService.transition()` 한 곳에서만 수행한다
- 브라우저 프로필: `%LOCALAPPDATA%\MySunoBrowserAgent\BrowserProfile`,
  프로세스 간 File Lock으로 단일 소유 보장

## 5. 데이터 흐름 (생성 Job 생명주기)

```text
MCP 호출 → Job 영속화(DRAFT→QUEUED), 즉시 job_id 반환
→ 워커 루프(asyncio, 동시 1개):
   STARTING_BROWSER → CHECKING_LOGIN
   → [로그인·CAPTCHA·약관 감지] USER_ACTION_REQUIRED + 토스트
       사용자가 브라우저에서 직접 처리 → suno_resume_task 재개
   → NAVIGATING → 결과 카드 기준점 저장
   → FILLING_FORM: 입력 후 textbox 실제 값 재확인(잘림·유니코드 검증)
   → AWAITING_APPROVAL(require_approval=true): 입력 요약 반환
       → suno_approve_task(job_id) 승인
   → SUBMITTING: DB 커밋 후 Create 1회 클릭(submit_attempted_at 기록)
   → 신규 카드 확인 → submit_confirmed=true → WAITING_FOR_GENERATION
   → RESULT_DETECTED → DOWNLOADING(모든 결과, SHA-256, Manifest)
   → COMPLETED
```

- Job 상태 Enum·필수 필드·전환 규칙은 2차 요구사항 §12를 그대로 채택한다.
- 완료 조건은 2차 기획서 §11.1(파일 존재·크기>0·SHA-256·Manifest)을 따른다.
  미리듣기 URL만으로 완료 처리하지 않는다.
- 재시작 복구: `SUBMITTING`~`DOWNLOADING`·`USER_ACTION_REQUIRED` 상태를
  복구 대상으로 조회하고, `SUBMITTING`은 재클릭 없이 화면 조사로 제출
  여부만 판정한다.
- 부분 실패: 결과 항목별 다운로드 실패를 기록하고, 1개 이상 성공 시
  `completed_with_warnings`를 결과 필드에 표시한다.

## 6. MCP 도구 (10종)

2차 요구사항 §17의 9종에 승인용 1종을 추가한다(데스크톱 UI 부재 보완).

| 도구 | 역할 |
|---|---|
| `suno_generate_music` | Simple 생성 Job 등록 |
| `suno_generate_custom_music` | Custom(제목·가사·스타일) 생성 Job 등록 |
| `suno_approve_task` | AWAITING_APPROVAL Job 승인 (신규) |
| `suno_get_task` | Job 상태·단계·결과·파일 경로 조회 |
| `suno_list_tasks` | Job 목록 조회 (state 필터, limit) |
| `suno_resume_task` | 사용자 개입 완료 후 재개 |
| `suno_cancel_task` | 미제출 Job 취소 (제출된 Job은 로컬 추적만 중단) |
| `suno_get_session_status` | 브라우저·로그인·Profile Lock 상태 |
| `suno_open_browser` | 로그인·수동 조작용 브라우저 표시 |
| `suno_list_capabilities` | 화면에서 탐지한 모델·모드·옵션 반환 |

모든 도구는 공통 Envelope(`success / tool / data / error /
requires_user_action / user_action`)를 반환한다(2차 요구사항 §17.2).
stdout에는 MCP 프로토콜 외 출력을 금지하고 로그는 stderr·파일로 보낸다.

## 7. 오류 처리와 사용자 개입

- 예외 계층: 2차 요구사항 §20 `SunoBrowserError` 트리 채택. 오류 코드는
  대문자 Snake Case, 사용자 조치 가능 여부를 구분하며, MCP 응답에는
  Stack Trace 대신 `diagnostic_id`를 전달한다.
- 사용자 개입: CAPTCHA·재로그인·약관은 실패가 아니라
  `USER_ACTION_REQUIRED`(reason: `captcha`/`login`/`terms`/`unknown_dialog`)로
  전환하고 브라우저 전면 표시 + 토스트 알림. 자동 우회 기능은 없다.
- 제출 불확실: 클릭 후 확인 불가 시 자동 재클릭하지 않고
  `SUBMIT_STATE_UNKNOWN`으로 전환, 사용자의 명시적 재제출 승인을 요구한다.
- Locator: 중앙 Catalog(JSON) + role/label/placeholder 우선순위 + fallback.
  2개 이상 매치 시 Ambiguous 오류. 실패 시 이름·마스킹 URL·매치 개수만 기록.
- 진단: 실패 시 스크린샷, 정리된 접근성 스냅샷, Catalog 버전, 앱 버전을
  diagnostics 폴더에 저장. 내보내기 전 민감정보 마스킹.

## 8. 영속성

- SQLite 테이블: `jobs`, `job_events`(append-only), `result_items`,
  `downloads`, `approvals`, `capability_snapshots`, `app_settings`
- 출력 구조·Manifest 스키마는 2차 요구사항 §16.3~16.4를 따른다
  (기본 출력: `%USERPROFILE%\Music\MySuno`)
- SQLite에 비밀번호·Cookie·토큰을 저장하지 않는다.
  자격증명은 브라우저 프로필 우선, 필요 시 Windows Credential Manager.

## 9. 테스트 전략 (superpowers TDD)

모든 기능은 superpowers:test-driven-development 스킬의
RED→GREEN→REFACTOR 사이클로 구현한다. 실패하는 테스트를 먼저 작성하고,
올바른 이유로 실패함을 확인한 뒤 최소 구현으로 통과시킨다.

| 계층 | 대상 | 실행 조건 |
|---|---|---|
| Unit | Job 상태 머신, Idempotency Guard, Locator 파서·fallback, Manifest·SHA-256, Envelope, 예외→코드 매핑 | 브라우저·계정 불필요, CI 자동 |
| Contract | 자체 제작 로컬 HTML Fixture(로그인/로그아웃/CAPTCHA/Simple/Custom/생성중/완료/레이블 변경 variant)에 대한 Page Object 계약 | 실제 Chromium, CI 자동 |
| Integration | Persistent Context, Download 이벤트, Profile Lock, 재시작 복구, MCP stdio round-trip | 실제 Chromium, CI 자동 |
| E2E | 실제 Suno 계정 수동 검증 | `RUN_SUNO_E2E=1` 명시 시에만, CI 제외, 크레딧 소모 경고 |

- 도메인 핵심 커버리지 80% 이상
- 구현 순서: 상태 머신 → Repository → Locator Catalog → Page Object →
  Workflow(Mock Page) → MCP Tool(Mock Client) → 통합 → 수동 E2E
- Contract Fixture는 실제 Suno HTML을 저장하지 않고 최소 구조만 자체 작성

## 10. 디자인 시스템 계약

- `design-md/awesome-design-md/figma/DESIGN.md`를 플랫폼 전체 사용자 UI의
  표준 디자인 시스템으로 채택한다.
- 라이트 테마: 문서 토큰 그대로(canvas/ink, pill 버튼, color-block).
- 다크 테마: 문서에 미정의(Known Gaps 명시)이므로 `block-navy`·
  `inverse-canvas`·`inverse-ink` 토큰을 기반으로 다크 팔레트를 파생
  정의한다. 이 파생 정의는 UI가 처음 생기는 하위 프로젝트
  (SP-A Desktop UI 후속 또는 SP-E)의 선행 태스크다.
- 폰트 대체 스택: Inter(sans) + JetBrains Mono(mono).
- SP-A MVP는 GUI가 없으므로 본 스펙에서는 계약 기록만 하고
  코드 차원의 디자인 작업은 없다.

## 11. 보안·라이선스 원칙 (요약)

2차 요구사항 §25~26을 그대로 채택한다. 핵심:

- 평문 자격증명 저장 금지, 로그에 Cookie·토큰 금지
- CAPTCHA 자동 해결·지문 위장·프록시 회전 기능 없음
- Tool 입력으로 임의 JavaScript·CSS Selector를 받지 않음
- SunoMCP MIT Notice를 `LICENSES/THIRD_PARTY_NOTICES.md`에 보존
- README에 Suno·AceDataCloud 비제휴 고지 포함

## 12. 플랫폼 로드맵 (후속 하위 프로젝트)

| 순서 | 하위 프로젝트 | SP-A와의 인터페이스 |
|---|---|---|
| SP-B | 기획·가사 레이어 (Theme Bible, Track Blueprint, 가사, Prompt Compiler) | SP-A의 MCP 도구 호출 |
| SP-C | 자산·믹싱 (FFmpeg 정규화·크로스페이드·챕터) | SP-A의 Manifest·출력 폴더 소비 |
| SP-D | Voice Character·품질 분석 | SP-A 다운로드 결과 분석 |
| SP-E | 검토·운영 UI (DESIGN.md 다크/라이트 첫 본격 적용) | SP-A~D 통합 조회·승인 |

각 하위 프로젝트는 별도 브레인스토밍 → 스펙 → 계획 사이클로 진행한다.

## 13. MVP 인수 기준

2차 요구사항 §30의 기능·보안·품질 체크리스트를 그대로 인수 기준으로 채택하되,
다음을 조정한다.

- 데스크톱 UI 관련 항목 제외 (승인·재개는 MCP 도구 + 토스트로 대체)
- `suno_approve_task` 도구 동작 항목 추가
- "superpowers TDD 사이클 준수(테스트 선행 커밋 이력)" 항목 추가
