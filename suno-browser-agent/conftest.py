import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "src"))


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_BROWSER_IT") == "1":
        return
    skip = pytest.mark.skip(reason="RUN_BROWSER_IT=1 필요 (headed 브라우저 기동)")
    for item in items:
        if "browser" in item.keywords:
            item.add_marker(skip)

    if os.environ.get("RUN_SUNO_E2E") != "1":
        skip_e2e = pytest.mark.skip(reason="RUN_SUNO_E2E=1 필요 (실제 Suno 계정·크레딧)")
        for item in items:
            if "e2e" in item.keywords:
                item.add_marker(skip_e2e)
