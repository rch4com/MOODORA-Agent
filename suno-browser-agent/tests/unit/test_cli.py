from suno_browser_agent.cli import main


def test_version_command_prints_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_doctor_command_exit_zero_on_success(capsys, monkeypatch, tmp_path):
    from suno_browser_agent.core.config import Settings

    monkeypatch.setattr(
        Settings,
        "default",
        classmethod(
            lambda cls: cls(
                app_data_dir=tmp_path / "app", output_dir=tmp_path / "out"
            )
        ),
    )
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "[OK ] app_data_dir" in out
    assert "[OK ] locator_catalog" in out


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
