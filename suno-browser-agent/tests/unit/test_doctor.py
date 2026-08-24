from suno_browser_agent.application.doctor import run_checks
from suno_browser_agent.core.config import Settings


def test_all_checks_pass_with_writable_dirs(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    results = run_checks(settings)
    assert [r.name for r in results] == [
        "app_data_dir", "output_dir", "sqlite", "locator_catalog", "playwright_browser", "profile_dir",
    ]
    assert all(r.ok for r in results), [r.detail for r in results if not r.ok]


def test_catalog_version_reported(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    catalog_check = [r for r in run_checks(settings) if r.name == "locator_catalog"]
    assert catalog_check[0].detail == "2026.07.1"


def test_catalog_check_contains_unexpected_errors(tmp_path, monkeypatch):
    import suno_browser_agent.application.doctor as doctor_module

    def boom():
        raise RuntimeError("boom")

    monkeypatch.setattr(doctor_module.LocatorCatalog, "default", staticmethod(boom))
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    results = doctor_module.run_checks(settings)
    catalog = [r for r in results if r.name == "locator_catalog"][0]
    assert catalog.ok is False
    assert "boom" in catalog.detail


def test_run_checks_includes_playwright_and_profile(tmp_path):
    from suno_browser_agent.application.doctor import run_checks
    from suno_browser_agent.core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    names = [r.name for r in run_checks(settings)]
    assert "playwright_browser" in names
    assert "profile_dir" in names
