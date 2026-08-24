"""개발용 실행 런처: python main.py <version|doctor|mcp|browser|profile>.

설치본은 pyproject의 콘솔 스크립트(`my-suno-agent`)로 실행한다. 이 파일은
저장소를 설치하지 않고 바로 돌릴 때 src/를 임포트 경로에 넣어주는 얇은
위임자이며, 명령 처리는 전부 suno_browser_agent.cli에 있다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from suno_browser_agent.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
