"""실제 Suno 로케이터 카탈로그 실측 프로브 (사용자 실행 전용).

에이전트와 **동일한** 해석 로직(browser.pages.base_page.resolve)으로 카탈로그의
각 후보가 현재 Suno DOM에서 몇 개 매치되는지 보고한다. 음악을 생성하지 않으며
(Create 버튼 클릭 없음) 크레딧을 소모하지 않는다. 화면을 읽기만 한다.

판정:
  [OK   ] count == 1  → 그대로 사용 가능
  [MISS ] count == 0  → 카탈로그 교정 필요(해당 화면에서 이 요소가 안 보이면 정상일 수 있음)
  [AMBIG] count >= 2  → 카탈로그 교정 필요(find는 모호 매치를 거부한다)

안전장치: RUN_SUNO_E2E=1 없이는 실행을 거부한다.

실행(suno-browser-agent 디렉터리에서):
    $env:RUN_SUNO_E2E = "1"
    python tests/e2e/probe_locators.py
"""

import asyncio
import os
import pathlib
import sys

# tests/e2e/ 에서 직접 실행해도 임포트가 되도록 src/를 경로에 추가한다.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from suno_browser_agent.application.app_context import AppContext  # noqa: E402
from suno_browser_agent.browser.pages.base_page import resolve  # noqa: E402
from suno_browser_agent.core.config import Settings  # noqa: E402

CREATE_URL = "https://suno.com/create"

# 카탈로그 전체 요소. (page_name, element, 어느 화면에서 1개여야 하는지 힌트)
TARGETS = [
    ("login", "login_marker", "로그아웃 화면에서 1개 (로그인 상태면 0개가 정상)"),
    ("create", "prompt_input", "Create 화면에서 1개 (로그인 판정의 핵심 지표)"),
    ("create", "custom_mode_toggle", "Create 화면 Custom 모드 스위치"),
    ("create", "title_input", "Custom 모드에서 제목 입력"),
    ("create", "lyrics_input", "Custom 모드에서 가사 입력"),
    ("create", "style_input", "Custom 모드에서 스타일 입력"),
    ("create", "instrumental_toggle", "Instrumental 스위치"),
    ("create", "model_selector", "모델 선택 콤보박스"),
    ("create", "create_button", "생성 버튼(클릭하지 않음)"),
    ("feed", "song_cards", "결과 피드 카드(article[data-song-id])"),
]


async def _run() -> int:
    ctx = AppContext.build(Settings.default())
    try:
        probe = await ctx.sessions.open_browser()
        print(f"\n초기 세션 판정: logged_in={probe.logged_in} "
              f"reason={probe.user_action_reason}\n")
        print("브라우저에서 로그인(필요 시 CAPTCHA 통과)한 뒤, Create 화면으로")
        print(f"이동하세요({CREATE_URL}). 준비되면 Enter를 누르세요.")
        input("... 준비되면 Enter: ")

        page = await ctx.runtime.page()
        print(f"\n현재 URL: {page.url}\n{'=' * 60}")
        for page_name, element, hint in TARGETS:
            specs = ctx.catalog.candidates(page_name, element)
            print(f"\n{page_name}.{element}  — {hint}")
            for i, spec in enumerate(specs):
                try:
                    count = await resolve(page, spec).count()
                except Exception as exc:  # noqa: BLE001 - 프로브는 계속 진행한다
                    print(f"  후보{i} by={spec.by} params={spec.params} → 오류: {exc}")
                    continue
                mark = "OK   " if count == 1 else ("MISS " if count == 0 else "AMBIG")
                print(f"  [{mark}] 후보{i} by={spec.by} params={spec.params} count={count}")
        print(f"\n{'=' * 60}")
        print("MISS/AMBIG 항목은 resources/locators/suno.default.json에서 교정하고")
        print("catalog_version을 올리세요(예: 2026.07.1 → 2026.07.2).")
    finally:
        await ctx.runtime.stop()
    return 0


def main() -> int:
    if os.environ.get("RUN_SUNO_E2E") != "1":
        print("거부: 실제 Suno 접속 프로브입니다. RUN_SUNO_E2E=1 을 설정하세요.")
        return 2
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
