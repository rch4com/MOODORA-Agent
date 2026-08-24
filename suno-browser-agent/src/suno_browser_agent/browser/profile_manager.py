"""브라우저 프로필 단일 소유 잠금 (스펙 §4.3).

Persistent Browser Profile은 동시에 한 프로세스만 소유한다.
주의: Windows의 os.kill(pid, 0)은 TerminateProcess를 호출하므로
liveness 체크에 절대 사용하지 않는다 — ctypes OpenProcess를 사용한다.
"""

import ctypes
import os
from pathlib import Path

from suno_browser_agent.core.exceptions import BrowserProfileLockedError

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return bool(ok) and exit_code.value == _STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class ProfileLock:
    def __init__(self, profile_dir: Path):
        self._lock_path = profile_dir / ".lock"
        self._acquired = False

    def acquire(self) -> None:
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        owner = self._owner_pid()
        if owner is not None and _pid_alive(owner):
            raise BrowserProfileLockedError(
                f"브라우저 프로필이 PID {owner} 프로세스에 의해 사용 중"
            )
        if self._lock_path.exists():
            # 검증된 사망 소유자 또는 손상 파일만 회수한다.
            # 파일이 없으면 unlink 없이 O_EXCL로 직행 — 경쟁자의 새 잠금을 지우지 않는다.
            self._lock_path.unlink(missing_ok=True)
        try:
            fd = os.open(self._lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as e:
            raise BrowserProfileLockedError(
                "잠금 생성 경쟁에서 다른 프로세스가 선점함"
            ) from e
        try:
            os.write(fd, str(os.getpid()).encode("ascii"))
        finally:
            os.close(fd)
        if self._owner_pid() != os.getpid():
            raise BrowserProfileLockedError("잠금 소유 검증 실패 — 경쟁자가 교체함")
        self._acquired = True

    def release(self) -> None:
        if not self._acquired:
            return
        if self._owner_pid() == os.getpid():
            self._lock_path.unlink(missing_ok=True)
        self._acquired = False

    def locked_by_other(self) -> bool:
        """이 인스턴스가 잠금을 쥐지 않았는데 살아있는 소유자가 있으면 True.

        같은 프로세스의 다른 인스턴스가 소유한 경우도 True다 — 잠금의 단위는
        인스턴스이며, 호출자는 '내가 지금 획득할 수 있는가'를 알고 싶어 한다.
        """
        if self._acquired:
            return False
        owner = self._owner_pid()
        return owner is not None and _pid_alive(owner)

    def _owner_pid(self) -> int | None:
        try:
            return int(self._lock_path.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            return None
