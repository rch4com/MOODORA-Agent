import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_BROWSER_IT") == "1":
        return
    skip = pytest.mark.skip(reason="RUN_BROWSER_IT=1 필요 (headed 브라우저 기동)")
    for item in items:
        if "browser" in item.keywords:
            item.add_marker(skip)
