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

## 후속 하드닝 (MVP 이후)

- 전체 src-layout 단일 패키지(`suno_browser_agent`) 마이그레이션 — 현재는 flat
  패키지 구성으로, site-packages 최상위 이름 충돌을 피하려면 재구성 필요.
- ProfileLock을 열린 핸들 기반 OS 파일 잠금으로 강화 (stale 동시 회수 잔여 창 봉쇄).
- CI 전역 타임아웃(pytest-timeout) 도입 검토.
- 실패 진단 아티팩트(스크린샷·diagnostic_id) — 현재 diagnostic_screenshot_on_failure
  플래그만 존재, 소비자 미구현. 2차 요구사항 §21.3·§30 품질 항목의 잔여 공백.
