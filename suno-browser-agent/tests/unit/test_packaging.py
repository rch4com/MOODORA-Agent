import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parent.parent.parent / "pyproject.toml"


def _config() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def test_entry_point_declared():
    cfg = _config()
    assert cfg["project"]["scripts"]["my-suno-agent"] == "main:main"


def test_resources_force_included():
    cfg = _config()
    force = cfg["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert any("resources" in k for k in force)


def test_production_deps_unchanged():
    cfg = _config()
    deps = cfg["project"]["dependencies"]
    names = {d.split(">=")[0].split("==")[0].strip() for d in deps}
    assert names == {"mcp", "pydantic", "playwright"}
