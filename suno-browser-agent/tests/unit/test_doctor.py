import pytest

import suno_browser_agent.application.doctor as doctor_module
from suno_browser_agent.application.doctor import run_checks
from suno_browser_agent.core.config import Settings

EXPECTED_CHECKS = [
    "runtime",
    "app_data_dir",
    "output_dir",
    "sqlite",
    "locator_catalog",
    "playwright_browser",
    "profile_dir",
    "mcp_stdio",
    "suno_reachable",
    "login_state",
]


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    """단위 테스트는 실제 Suno에 접속하지 않는다."""
    monkeypatch.setattr(doctor_module, "_http_status", lambda url, timeout: 200)


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


def _mark_logged_in(settings: Settings) -> None:
    """로그인 흔적(쿠키 저장소)이 있는 프로필을 흉내 낸다."""
    cookies = settings.profile_dir / "Default" / "Network" / "Cookies"
    cookies.parent.mkdir(parents=True, exist_ok=True)
    cookies.write_bytes(b"sqlite-ish")


def test_all_checks_pass_with_writable_dirs(tmp_path):
    settings = _settings(tmp_path)
    _mark_logged_in(settings)
    results = run_checks(settings)
    assert [r.name for r in results] == EXPECTED_CHECKS
    assert all(r.ok for r in results), [r.detail for r in results if not r.ok]


def test_catalog_version_reported(tmp_path):
    settings = _settings(tmp_path)
    catalog_check = [r for r in run_checks(settings) if r.name == "locator_catalog"]
    assert catalog_check[0].detail == "2026.07.1"


def test_catalog_check_contains_unexpected_errors(tmp_path, monkeypatch):
    def boom():
        raise RuntimeError("boom")

    monkeypatch.setattr(doctor_module.LocatorCatalog, "default", staticmethod(boom))
    settings = _settings(tmp_path)
    results = doctor_module.run_checks(settings)
    catalog = [r for r in results if r.name == "locator_catalog"][0]
    assert catalog.ok is False
    assert "boom" in catalog.detail


def test_runtime_check_reports_python_and_app_version(tmp_path):
    runtime = _check_named(run_checks(_settings(tmp_path)), "runtime")
    assert runtime.ok is True
    assert "0.1.0" in runtime.detail
    assert "Python" in runtime.detail


def test_mcp_stdio_check_assembles_without_recovering_jobs(tmp_path, monkeypatch):
    # 서버 실조립은 재시작 복구(상태 변경)를 수반한다. doctor는 그걸 하면 안 된다.
    import suno_browser_agent.application.recovery_service as recovery_module

    def forbidden(self):  # pragma: no cover - 호출되면 테스트가 실패한다
        raise AssertionError("doctor가 재시작 복구를 실행했다")

    monkeypatch.setattr(recovery_module.RecoveryService, "recover", forbidden)
    mcp = _check_named(run_checks(_settings(tmp_path)), "mcp_stdio")
    assert mcp.ok is True


def test_suno_reachable_reports_status_code(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor_module, "_http_status", lambda url, timeout: 200)
    check = _check_named(run_checks(_settings(tmp_path)), "suno_reachable")
    assert check.ok is True
    assert "200" in check.detail


def test_suno_reachable_fails_when_network_is_down(tmp_path, monkeypatch):
    from urllib.error import URLError

    def down(url, timeout):
        raise URLError("getaddrinfo failed")

    monkeypatch.setattr(doctor_module, "_http_status", down)
    check = _check_named(run_checks(_settings(tmp_path)), "suno_reachable")
    assert check.ok is False
    assert "getaddrinfo failed" in check.detail


def test_login_state_is_estimated_from_profile_without_launching_browser(tmp_path):
    settings = _settings(tmp_path)
    logged_out = _check_named(run_checks(settings), "login_state")
    assert logged_out.ok is False
    assert "최초 로그인" in logged_out.detail

    _mark_logged_in(settings)
    logged_in = _check_named(run_checks(settings), "login_state")
    assert logged_in.ok is True
    assert "추정" in logged_in.detail


def test_checks_never_print_cookie_contents(tmp_path):
    settings = _settings(tmp_path)
    cookies = settings.profile_dir / "Default" / "Network" / "Cookies"
    cookies.parent.mkdir(parents=True, exist_ok=True)
    cookies.write_bytes(b"__Secure-next-auth.session-token=super-secret-value")
    details = " ".join(r.detail for r in run_checks(settings))
    assert "super-secret-value" not in details


def _check_named(results, name):
    return [r for r in results if r.name == name][0]
