import ast
from pathlib import Path

BROWSER_DIR = Path(__file__).resolve().parent.parent.parent / "browser"


def _imported_modules(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_browser_layer_never_imports_application():
    violations = []
    for py_file in BROWSER_DIR.rglob("*.py"):
        for module in _imported_modules(py_file):
            if module == "application" or module.startswith("application."):
                violations.append(f"{py_file.name}: {module}")
    assert violations == []
