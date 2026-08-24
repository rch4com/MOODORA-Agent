import json

import pytest

from suno_browser_agent.browser.locator_catalog import LocatorCatalog, LocatorSpec
from suno_browser_agent.core.exceptions import ConfigurationError, LocatorNotFoundError


def test_default_catalog_loads():
    catalog = LocatorCatalog.default()
    assert catalog.version == "2026.07.1"


def test_candidates_preserve_declared_order():
    catalog = LocatorCatalog.default()
    specs = catalog.candidates("create", "prompt_input")
    assert specs[0] == LocatorSpec(
        by="role", params={"role": "textbox", "name": "Song description"}
    )
    assert specs[1].by == "placeholder"


def test_missing_element_raises():
    catalog = LocatorCatalog.default()
    with pytest.raises(LocatorNotFoundError):
        catalog.candidates("create", "no_such_element")
    with pytest.raises(LocatorNotFoundError):
        catalog.candidates("no_such_page", "prompt_input")


def test_invalid_by_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({
            "catalog_version": "x",
            "pages": {"p": {"e": [{"by": "xpath", "value": "//div"}]}},
        }),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError):
        LocatorCatalog.load(bad)


def test_missing_version_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"pages": {}}), encoding="utf-8")
    with pytest.raises(ConfigurationError):
        LocatorCatalog.load(bad)


def test_candidates_returns_copy():
    catalog = LocatorCatalog.default()
    specs = catalog.candidates("create", "prompt_input")
    specs.clear()
    assert len(catalog.candidates("create", "prompt_input")) == 2


def test_params_are_read_only():
    catalog = LocatorCatalog.default()
    spec = catalog.candidates("create", "prompt_input")[0]
    with pytest.raises(TypeError):
        spec.params["name"] = "x"
