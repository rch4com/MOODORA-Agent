"""중앙 Locator Catalog (스펙 §7, 2차 요구사항 §10).

Locator는 코드에 하드코딩하지 않고 버전 관리되는 JSON에서 불러온다.
Playwright 해석(실제 탐색)은 Plan 2의 Page Object에서 수행한다.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from suno_browser_agent.core.exceptions import ConfigurationError, LocatorNotFoundError

ALLOWED_BY = frozenset({"role", "label", "placeholder", "text", "test_id", "css"})

_DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent
    / "resources" / "locators" / "suno.default.json"
)


@dataclass(frozen=True, eq=True)
class LocatorSpec:
    by: str
    params: Mapping[str, str]

    def __post_init__(self):
        if self.by not in ALLOWED_BY:
            raise ConfigurationError(f"허용되지 않는 locator 방식: {self.by}")


class LocatorCatalog:
    def __init__(self, version: str, pages: dict[str, dict[str, list[LocatorSpec]]]):
        self.version = version
        self._pages = pages

    @classmethod
    def load(cls, path: Path) -> "LocatorCatalog":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise ConfigurationError(f"catalog 로드 실패: {path}: {e}") from e
        version = data.get("catalog_version")
        if not version:
            raise ConfigurationError(f"catalog_version 누락: {path}")
        pages: dict[str, dict[str, list[LocatorSpec]]] = {}
        for page_name, elements in data.get("pages", {}).items():
            pages[page_name] = {}
            for element_name, specs in elements.items():
                parsed = []
                for raw in specs:
                    raw = dict(raw)
                    by = raw.pop("by", None)
                    if by is None:
                        raise ConfigurationError(
                            f"'by' 누락: {page_name}.{element_name}"
                        )
                    parsed.append(LocatorSpec(by=by, params=MappingProxyType(raw)))
                pages[page_name][element_name] = parsed
        return cls(version=version, pages=pages)

    @classmethod
    def default(cls) -> "LocatorCatalog":
        return cls.load(_DEFAULT_PATH)

    def candidates(self, page: str, element: str) -> list[LocatorSpec]:
        try:
            return list(self._pages[page][element])
        except KeyError:
            raise LocatorNotFoundError(f"{page}.{element}") from None
