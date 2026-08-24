import os
import subprocess
import sys

import pytest

from suno_browser_agent.browser.profile_manager import ProfileLock
from suno_browser_agent.core.exceptions import BrowserProfileLockedError


def test_acquire_creates_lock_with_own_pid(tmp_path):
    lock = ProfileLock(tmp_path / "profile")
    lock.acquire()
    assert (tmp_path / "profile" / ".lock").read_text() == str(os.getpid())
    lock.release()
    assert not (tmp_path / "profile" / ".lock").exists()


def test_second_acquire_by_live_owner_raises(tmp_path):
    first = ProfileLock(tmp_path / "profile")
    first.acquire()
    second = ProfileLock(tmp_path / "profile")
    with pytest.raises(BrowserProfileLockedError):
        second.acquire()
    first.release()


def test_stale_lock_is_reclaimed(tmp_path):
    dead = subprocess.run(
        [sys.executable, "-c", "import os; print(os.getpid())"],
        capture_output=True,
        text=True,
        check=True,
    )
    dead_pid = dead.stdout.strip()
    profile = tmp_path / "profile"
    profile.mkdir(parents=True)
    (profile / ".lock").write_text(dead_pid)
    lock = ProfileLock(profile)
    lock.acquire()  # 죽은 소유자의 잠금은 회수되어야 함
    assert (profile / ".lock").read_text() == str(os.getpid())
    lock.release()


def test_locked_by_other_detection(tmp_path):
    first = ProfileLock(tmp_path / "profile")
    first.acquire()
    second = ProfileLock(tmp_path / "profile")
    assert second.locked_by_other() is True
    assert first.locked_by_other() is False
    first.release()
    assert second.locked_by_other() is False


def test_corrupt_lock_file_is_reclaimed(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir(parents=True)
    (profile / ".lock").write_text("not-a-pid")
    lock = ProfileLock(profile)
    lock.acquire()
    lock.release()


def test_lost_creation_race_maps_to_locked_error(tmp_path, monkeypatch):
    lock = ProfileLock(tmp_path / "profile")

    def losing_open(*args, **kwargs):
        raise FileExistsError

    monkeypatch.setattr("suno_browser_agent.browser.profile_manager.os.open", losing_open)
    with pytest.raises(BrowserProfileLockedError):
        lock.acquire()


def test_release_does_not_remove_foreign_lock(tmp_path):
    profile = tmp_path / "profile"
    lock = ProfileLock(profile)
    lock.acquire()
    (profile / ".lock").write_text("999999999", encoding="ascii")
    lock.release()
    assert (profile / ".lock").exists()
