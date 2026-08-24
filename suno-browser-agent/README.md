# MySuno Browser Agent (SP-A)

사용자 본인의 Suno 계정을 표시형(Headed) 브라우저로 조작하여 음악 생성을
자동화하는 Windows 로컬 프로그램. 로컬 stdio MCP 서버를 제공한다.

> This project is an independent browser automation tool and is not
> affiliated with or endorsed by Suno or AceDataCloud.

- 사용자는 본인 계정과 본인 구독만 사용해야 한다.
- CAPTCHA 자동 우회·브라우저 지문 위장 기능은 포함하지 않는다.

설계 문서: `../docs/superpowers/specs/2026-07-20-suno-browser-agent-design.md`

## 실행

- 개발: `python main.py mcp` (stdio MCP 서버), `python main.py doctor`
- 설치 후: `my-suno-agent mcp`

## doctor (2차 요구사항 §28)

`my-suno-agent doctor`(개발 시 `python main.py doctor`)는 크레딧 소모 없이 환경을
점검하고, 하나라도 실패하면 종료 코드 1을 낸다.

| 점검 | 내용 |
|---|---|
| `runtime` | Python·앱 버전 (Python 3.12 이상) |
| `app_data_dir`·`output_dir`·`profile_dir` | 경로 생성과 쓰기 권한 |
| `sqlite` | DB 연결과 스키마 프로비저닝 |
| `locator_catalog` | 카탈로그 파싱과 버전 |
| `playwright_browser` | Chromium 설치 여부 |
| `mcp_stdio` | stdio 서버 조립 가능 여부 |
| `suno_reachable` | suno.com 도달 여부 (HTTP 상태 코드만) |
| `login_state` | 프로필 쿠키 저장소로 세션 흔적 추정 |

- `mcp_stdio`는 서버를 기동하지 않는다. 실조립은 재시작 복구(Job 상태 변경)를
  수반하므로 doctor는 부작용 없는 범위만 확인한다.
- `login_state`는 브라우저를 켜지 않는 **추정**이다. 세션 만료 여부까지 보려면
  `my-suno-agent browser open`으로 직접 확인한다.
- §28의 "Credential Manager 접근"은 점검 대상이 없다 — `CredentialStore`는 Suno가
  직접 ID·비밀번호 로그인을 제공할 때만 켜는 선택 기능(§8.2)이라 미도입 상태다.

## 구조

소스는 `src/suno_browser_agent/` 단일 패키지(src-layout)다. 계층(core·application·
browser·persistence·tools·notifications)과 `resources/`가 모두 이 패키지 안에 있어
wheel은 최상위 이름 하나(`suno_browser_agent`)만 싣는다. 루트의 `main.py`는 저장소를
설치하지 않고 돌릴 때 `src/`를 임포트 경로에 넣어주는 개발용 런처다.

## 실패 진단 (2차 요구사항 §21.3)

UI 자동화 실패로 Job이 FAILED가 되면 `diagnostic_id`를 발급하고
`%LOCALAPPDATA%\MySunoBrowserAgent\diagnostics\<diagnostic_id>\`에 자료를 남긴다.

- `context.json` — 마스킹된 URL(Query 값 제거)·현재 단계·오류 코드·마스킹된 오류
  메시지·앱 버전·Locator Catalog 버전·제한된 접근성 Snapshot
- `screenshot.png` — `diagnostic_screenshot_on_failure`가 참이고 브라우저가 이미
  떠 있을 때만 (진단 때문에 브라우저를 새로 기동하지 않는다)

`diagnostic_id`는 Job 레코드와 `suno_get_task` 응답, 로그에 함께 기록된다.
진단 수집 실패는 원인 예외를 가리지 않고 삼킨다.

## 후속 하드닝 (MVP 이후)

- ProfileLock을 열린 핸들 기반 OS 파일 잠금으로 강화 (stale 동시 회수 잔여 창 봉쇄).
- CI 전역 타임아웃(pytest-timeout) 도입 검토.
- Playwright Trace 수집('고급 진단 설정 시' 항목)과 진단 패키지 내보내기 도구.
