from application.doctor import run_checks
from core.config import Settings


def test_all_checks_pass_with_writable_dirs(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    results = run_checks(settings)
    assert [r.name for r in results] == [
        "app_data_dir", "output_dir", "sqlite", "locator_catalog",
    ]
    assert all(r.ok for r in results), [r.detail for r in results if not r.ok]


def test_catalog_version_reported(tmp_path):
    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    catalog_check = [r for r in run_checks(settings) if r.name == "locator_catalog"]
    assert catalog_check[0].detail == "2026.07.1"
