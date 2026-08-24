from suno_browser_agent.application.app_context import AppContext
from suno_browser_agent.core.config import Settings


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


def test_build_shares_single_repo(tmp_path):
    ctx = AppContext.build(_settings(tmp_path))
    assert ctx.job_service.repo is ctx.repo
    assert ctx.sessions._repo is ctx.repo
    assert ctx.runtime.running is False  # 조립만으로 브라우저 미기동


def test_build_uses_catalog_version(tmp_path):
    ctx = AppContext.build(_settings(tmp_path))
    job = ctx.job_service.create_job(
        __import__("suno_browser_agent.core.types", fromlist=["JobType"]).JobType.GENERATE,
        {"prompt": "x"},
    )
    assert job.locator_catalog_version == ctx.catalog.version
