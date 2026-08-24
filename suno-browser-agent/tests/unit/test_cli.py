from suno_browser_agent.cli import main


def test_version_command_prints_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_doctor_command_exit_zero_on_success(capsys, monkeypatch, tmp_path):
    import suno_browser_agent.application.doctor as doctor_module
    from suno_browser_agent.core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    monkeypatch.setattr(Settings, "default", classmethod(lambda cls: settings))
    # 실제 Suno 접속과 로그인 흔적은 doctor의 점검 대상 — 여기서는 정상 환경을 흉내 낸다.
    monkeypatch.setattr(doctor_module, "_http_status", lambda url, timeout: 200)
    cookies = settings.profile_dir / "Default" / "Network" / "Cookies"
    cookies.parent.mkdir(parents=True, exist_ok=True)
    cookies.write_bytes(b"sqlite-ish")

    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "[OK ] app_data_dir" in out
    assert "[OK ] locator_catalog" in out
    assert "[OK ] mcp_stdio" in out


def test_doctor_command_exit_one_when_a_check_fails(capsys, monkeypatch, tmp_path):
    import suno_browser_agent.application.doctor as doctor_module
    from suno_browser_agent.core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    monkeypatch.setattr(Settings, "default", classmethod(lambda cls: settings))
    monkeypatch.setattr(doctor_module, "_http_status", lambda url, timeout: 200)

    # 쿠키 흔적이 없는 새 프로필 = 최초 로그인 필요.
    assert main(["doctor"]) == 1
    assert "[FAIL] login_state" in capsys.readouterr().out


def test_profile_reset_removes_profile(tmp_path, monkeypatch, capsys):
    from suno_browser_agent.core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    settings.profile_dir.mkdir(parents=True)
    (settings.profile_dir / "marker").write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        Settings, "default", classmethod(lambda cls: settings)
    )
    from suno_browser_agent.cli import main

    assert main(["profile", "reset", "--yes"]) == 0
    assert not settings.profile_dir.exists()


def test_doctor_survives_console_that_cannot_encode_every_character(
    monkeypatch, tmp_path
):
    """cp949 콘솔에 없는 문자가 점검 결과에 섞여도 doctor는 죽지 않는다."""
    import io
    import sys

    import suno_browser_agent.application.doctor as doctor_module
    from suno_browser_agent.core.config import Settings

    settings = Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")
    monkeypatch.setattr(Settings, "default", classmethod(lambda cls: settings))
    monkeypatch.setattr(
        doctor_module,
        "run_checks",
        lambda s: [doctor_module.CheckResult("login_state", True, "세션 흔적 — 있음")],
    )
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp949", newline="")
    monkeypatch.setattr(sys, "stdout", console)

    assert main(["doctor"]) == 0
    console.flush()
    assert "login_state" in console.buffer.getvalue().decode("cp949", errors="replace")
