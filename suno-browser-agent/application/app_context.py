"""애플리케이션 조립 컨텍스트 (스펙 §4.1 단일 프로세스 소유).

SQLite 커넥션은 프로세스에 1개다 — job_events의 MAX+1 시퀀스 전제
(persistence/repositories.py 참조)를 지키기 위해 repo를 전 서비스가 공유한다.
"""

from dataclasses import dataclass

from application.job_service import JobService
from application.recovery_service import RecoveryService
from application.session_service import BrowserSessionService
from browser.locator_catalog import LocatorCatalog
from browser.runtime import BrowserRuntime
from core import __version__
from core.config import Settings
from notifications import build_notifier
from notifications.base import Notifier
from persistence.database import connect
from persistence.repositories import JobRepository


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
