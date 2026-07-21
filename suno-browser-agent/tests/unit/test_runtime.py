import pytest

import browser.runtime as runtime_module
from browser.profile_manager import ProfileLock
from browser.runtime import BrowserRuntime
from core.config import Settings
from core.exceptions import BrowserLaunchError


def _settings(tmp_path) -> Settings:
    return Settings(app_data_dir=tmp_path / "app", output_dir=tmp_path / "out")


def test_not_running_initially(tmp_path):
    runtime = BrowserRuntime(_settings(tmp_path))
    assert runtime.running is False
    assert runtime.profile_locked_by_other() is False


async def test_launch_failure_wraps_and_releases_lock(tmp_path, monkeypatch):
    def boom():
        raise RuntimeError("driver missing")

    monkeypatch.setattr(runtime_module, "async_playwright", boom)
    settings = _settings(tmp_path)
    runtime = BrowserRuntime(settings)
    with pytest.raises(BrowserLaunchError):
        await runtime.start()
    assert runtime.running is False
    # 실패 시 잠금이 해제되어 다른 소유자가 획득 가능해야 함
    other = ProfileLock(settings.profile_dir)
    other.acquire()
    other.release()


async def test_stop_releases_lock_even_if_close_fails(tmp_path):
    settings = _settings(tmp_path)
    runtime = BrowserRuntime(settings)

    class FailingContext:
        pages = []

        async def close(self):
            raise RuntimeError("browser already dead")

    class FakePw:
        stopped = False

        async def stop(self):
            FakePw.stopped = True

    runtime._lock.acquire()
    runtime._context = FailingContext()
    runtime._pw = FakePw()
    with pytest.raises(RuntimeError):
        await runtime.stop()
    assert runtime.running is False
    assert FakePw.stopped is True
    other = ProfileLock(settings.profile_dir)
    other.acquire()
    other.release()
