"""환경 점검 (스펙 §3.1 doctor). 생성 작업 없이 검사하며 민감정보를 출력하지 않는다."""

from dataclasses import dataclass
from pathlib import Path

from browser.locator_catalog import LocatorCatalog
from core.config import Settings
from core.exceptions import SunoBrowserError
from persistence.database import connect


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def _check_dir(name: str, path: Path) -> CheckResult:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return CheckResult(name, True, str(path))
    except OSError as e:
        return CheckResult(name, False, f"{path}: {e}")


def _check_sqlite(db_path: Path) -> CheckResult:
    try:
        conn = connect(db_path)
        conn.execute("SELECT 1")
        conn.close()
        return CheckResult("sqlite", True, str(db_path))
    except Exception as e:  # noqa: BLE001 - 점검 결과로 보고
        return CheckResult("sqlite", False, str(e))


def _check_catalog() -> CheckResult:
    try:
        catalog = LocatorCatalog.default()
        return CheckResult("locator_catalog", True, catalog.version)
    except SunoBrowserError as e:
        return CheckResult("locator_catalog", False, e.code)


def run_checks(settings: Settings) -> list[CheckResult]:
    return [
        _check_dir("app_data_dir", settings.app_data_dir),
        _check_dir("output_dir", settings.output_dir),
        _check_sqlite(settings.db_path),
        _check_catalog(),
    ]
