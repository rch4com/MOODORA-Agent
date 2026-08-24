import logging
import sys

from suno_browser_agent.core.logging import setup_logging


def test_logging_never_uses_stdout(tmp_path):
    setup_logging(tmp_path / "logs")
    handlers = logging.getLogger().handlers
    assert handlers, "핸들러가 등록되어야 함"
    for handler in handlers:
        stream = getattr(handler, "stream", None)
        assert stream is not sys.stdout


def test_log_file_created(tmp_path):
    setup_logging(tmp_path / "logs")
    logging.getLogger("test").info("hello")
    assert (tmp_path / "logs" / "agent.log").exists()
