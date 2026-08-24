"""MySuno Browser Agent 패키지 루트.

site-packages 최상위 이름 충돌을 피하려고 모든 계층(core·application·browser·
persistence·tools·notifications)을 이 단일 패키지 아래에 둔다.
"""

from suno_browser_agent.core import __version__

__all__ = ["__version__"]
