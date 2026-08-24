import subprocess
import sys
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PYPROJECT = PROJECT_ROOT / "pyproject.toml"
PACKAGE_DIR = PROJECT_ROOT / "src" / "suno_browser_agent"

# 평면 배치 시절의 최상위 이름들. site-packages 최상위에 실리면 다른 배포본과
# 충돌하므로 되살아나면 안 된다.
FLAT_PACKAGES = (
    "core",
    "application",
    "browser",
    "persistence",
    "tools",
    "notifications",
    "resources",
)


def _config() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def test_entry_point_declared():
    cfg = _config()
    assert cfg["project"]["scripts"]["my-suno-agent"] == "suno_browser_agent.cli:main"


def test_wheel_ships_single_top_level_package():
    cfg = _config()
    packages = cfg["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"]
    assert packages == ["src/suno_browser_agent"]


def test_resources_live_inside_the_package():
    # 패키지 안에 있어야 wheel에 함께 실리고 설치본에서도 같은 상대 경로로 열린다.
    assert (PACKAGE_DIR / "resources" / "locators" / "suno.default.json").is_file()


def test_no_flat_top_level_packages_remain():
    leftovers = [name for name in FLAT_PACKAGES if (PROJECT_ROOT / name).is_dir()]
    assert leftovers == []


def test_dev_launcher_runs_without_install():
    # README가 안내하는 개발 실행 경로(python main.py)는 설치 없이 동작해야 한다.
    proc = subprocess.run(
        [sys.executable, "main.py", "version"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "0.1.0"


def test_production_deps_unchanged():
    cfg = _config()
    deps = cfg["project"]["dependencies"]
    names = {d.split(">=")[0].split("==")[0].strip() for d in deps}
    assert names == {"mcp", "pydantic", "playwright"}
