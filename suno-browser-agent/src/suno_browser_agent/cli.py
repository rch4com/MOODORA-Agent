"""CLI 진입점: python main.py <version|doctor|mcp>"""

import argparse
import sys

from suno_browser_agent.core import __version__


def main(argv: list[str] | None = None) -> int:
    # Windows 콘솔(cp949 등)이 표현하지 못하는 문자가 섞여도 진단 출력이 죽지
    # 않게 한다. 인코딩은 그대로 두고 오류 처리만 바꾼다 — MCP stdout은 SDK가
    # 별도 UTF-8 래퍼로 감싸므로 프로토콜에는 영향이 없다.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    parser = argparse.ArgumentParser(prog="my-suno-agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="버전 출력")
    sub.add_parser("doctor", help="환경 점검")
    sub.add_parser("mcp", help="stdio MCP 서버 실행")
    sub.add_parser("browser", help="브라우저 열기").add_argument("action", choices=["open"])
    profile_parser = sub.add_parser("profile", help="프로필 관리")
    profile_parser.add_argument("action", choices=["reset"])
    profile_parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "version":
        print(__version__)
        return 0

    if args.command == "doctor":
        from suno_browser_agent.application.doctor import run_checks
        from suno_browser_agent.core.config import Settings

        results = run_checks(Settings.default())
        for r in results:
            mark = "OK " if r.ok else "FAIL"
            print(f"[{mark}] {r.name}: {r.detail}")
        return 0 if all(r.ok for r in results) else 1

    if args.command == "mcp":
        from suno_browser_agent.core.config import Settings
        from suno_browser_agent.core.logging import setup_logging
        from suno_browser_agent.core.server import build_server

        settings = Settings.default()
        setup_logging(settings.log_dir)
        build_server(settings).run()  # stdio; stdout은 MCP 프로토콜 전용 (복구는 조립 내부에서 수행)
        return 0

    if args.command == "browser" and args.action == "open":
        import asyncio
        from suno_browser_agent.application.app_context import AppContext
        from suno_browser_agent.core.config import Settings

        settings = Settings.default()
        ctx = AppContext.build(settings)

        async def _open_and_wait() -> None:
            await ctx.sessions.open_browser()
            try:
                input("브라우저를 닫으려면 Enter를 누르세요...")
            finally:
                # Ctrl+C·EOF 등 대기 중 예외에도 브라우저·프로필 락을 정리한다.
                await ctx.runtime.stop()

        # 단일 이벤트 루프에서 열기·대기·닫기를 모두 수행한다 — BrowserRuntime의
        # asyncio.Lock은 최초 사용 루프에 귀속되므로, asyncio.run()을 두 번
        # 호출하면 stop()에서 "다른 이벤트 루프에 귀속됨" 오류가 난다.
        asyncio.run(_open_and_wait())
        return 0

    if args.command == "profile" and args.action == "reset":
        import shutil
        from suno_browser_agent.core.config import Settings

        settings = Settings.default()
        if not args.yes:
            print("프로필을 삭제하려면 --yes를 붙이세요")
            return 1
        if settings.profile_dir.exists():
            shutil.rmtree(settings.profile_dir)
        print(f"프로필 삭제됨: {settings.profile_dir}")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
