import pytest

import suno_browser_agent.browser.runtime as runtime_module
from suno_browser_agent.browser.profile_manager import ProfileLock
from suno_browser_agent.browser.runtime import BrowserRuntime
from suno_browser_agent.core.config import Settings
from suno_browser_agent.core.exceptions import BrowserLaunchError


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


import asyncio


class _FakeContext:
    pages = []

    async def close(self):
        pass


class _FakeChromium:
    def __init__(self, counter):
        self._counter = counter

    async def launch_persistent_context(self, *args, **kwargs):
        self._counter["launches"] += 1
        await asyncio.sleep(0.05)
        return _FakeContext()


class _FakePw:
    def __init__(self, counter):
        self.chromium = _FakeChromium(counter)

    async def stop(self):
        pass


class _FakePwFactory:
    def __init__(self, counter):
        self._counter = counter

    async def start(self):
        return _FakePw(self._counter)


async def test_concurrent_start_launches_once(tmp_path, monkeypatch):
    counter = {"launches": 0}
    monkeypatch.setattr(
        runtime_module, "async_playwright", lambda: _FakePwFactory(counter)
    )
    runtime = BrowserRuntime(_settings(tmp_path))
    await asyncio.gather(runtime.start(), runtime.start())
    assert counter["launches"] == 1
    await runtime.stop()


class _FakeOpenPage:
    def __init__(self, closed=False):
        self._closed = closed

    def is_closed(self):
        return self._closed


async def test_page_prefers_most_recent_open_page(tmp_path):
    runtime = BrowserRuntime(_settings(tmp_path))
    first, second, closed = _FakeOpenPage(), _FakeOpenPage(), _FakeOpenPage(closed=True)

    class _Ctx:
        pages = [first, second, closed]

    runtime._context = _Ctx()
    assert await runtime.page() is second


def test_interaction_lock_is_shared_property(tmp_path):
    runtime = BrowserRuntime(_settings(tmp_path))
    assert isinstance(runtime.interaction_lock, asyncio.Lock)
    assert runtime.interaction_lock is runtime.interaction_lock
