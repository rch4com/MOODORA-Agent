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
