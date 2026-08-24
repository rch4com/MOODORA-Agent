"""애플리케이션 조립 컨텍스트 (스펙 §4.1 단일 프로세스 소유).

SQLite 커넥션은 프로세스에 1개다 — job_events의 MAX+1 시퀀스 전제
(persistence/repositories.py 참조)를 지키기 위해 repo를 전 서비스가 공유한다.
"""

from dataclasses import dataclass

from suno_browser_agent.application.job_service import JobService
from suno_browser_agent.application.recovery_service import RecoveryService
from suno_browser_agent.application.session_service import BrowserSessionService
from suno_browser_agent.browser.locator_catalog import LocatorCatalog
from suno_browser_agent.browser.runtime import BrowserRuntime
from suno_browser_agent.core import __version__
from suno_browser_agent.core.config import Settings
from suno_browser_agent.notifications import build_notifier
from suno_browser_agent.notifications.base import Notifier
from suno_browser_agent.persistence.database import connect
from suno_browser_agent.persistence.repositories import JobRepository


@dataclass
class AppContext:
    settings: Settings
    runtime: BrowserRuntime
    catalog: LocatorCatalog
    repo: JobRepository
    job_service: JobService
    sessions: BrowserSessionService
    recovery: RecoveryService
    notifier: Notifier

    @classmethod
    def build(cls, settings: Settings) -> "AppContext":
        runtime = BrowserRuntime(settings)
        catalog = LocatorCatalog.default()
        repo = JobRepository(connect(settings.db_path))
        job_service = JobService(
            repo, app_version=__version__, catalog_version=catalog.version
        )
        sessions = BrowserSessionService(runtime, catalog, repo=repo)
        recovery = RecoveryService(repo, job_service)
        notifier = build_notifier()
        return cls(
            settings=settings,
            runtime=runtime,
            catalog=catalog,
            repo=repo,
            job_service=job_service,
            sessions=sessions,
            recovery=recovery,
            notifier=notifier,
        )
