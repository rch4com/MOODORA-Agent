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
    from suno_browser_agent.application.app_context import AppContext
    from suno_browser_agent.core.config import Settings

    ctx = AppContext.build(
        Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    )
    try:
        status = await ctx.sessions.open_browser()
        # 최초 실행 시 로그인 화면 — 사용자가 로그인 후 재확인
        assert status.logged_in in ("yes", "no", "unknown")
    finally:
        await ctx.runtime.stop()
