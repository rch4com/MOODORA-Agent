import ast
from pathlib import Path

PACKAGE = "suno_browser_agent"
PACKAGE_DIR = Path(__file__).resolve().parent.parent.parent / "src" / PACKAGE
BROWSER_DIR = PACKAGE_DIR / "browser"
TOOLS_DIR = PACKAGE_DIR / "tools"


def _imported_modules(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def _layer_of(module: str) -> str:
    """임포트 대상의 계층 이름 (suno_browser_agent.browser.pages → browser)."""
    parts = module.split(".")
    if parts and parts[0] == PACKAGE:
        parts = parts[1:]
    return parts[0] if parts else ""


def _violations(directory: Path, forbidden_layers: set[str]) -> list[str]:
    found = []
    for py_file in directory.rglob("*.py"):
        for module in _imported_modules(py_file):
            if _layer_of(module) in forbidden_layers:
                found.append(f"{py_file.name}: {module}")
    return found


def test_browser_layer_never_imports_application():
    assert _violations(BROWSER_DIR, {"application"}) == []


def test_tools_layer_never_imports_browser_or_playwright():
    assert _violations(TOOLS_DIR, {"browser", "playwright"}) == []


def test_browser_layer_never_imports_tools():
    assert _violations(BROWSER_DIR, {"tools"}) == []
