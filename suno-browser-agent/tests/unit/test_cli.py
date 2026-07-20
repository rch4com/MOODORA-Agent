from main import main


def test_version_command_prints_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_doctor_command_exit_zero_on_success(capsys, monkeypatch, tmp_path):
    from core.config import Settings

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
