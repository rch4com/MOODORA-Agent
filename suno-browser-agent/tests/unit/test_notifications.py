from suno_browser_agent.notifications.base import Notifier
from suno_browser_agent.notifications.null import NullNotifier
from suno_browser_agent.notifications.windows import WindowsToastNotifier


def test_null_notifier_is_noop():
    NullNotifier().notify("t", "m")  # 예외 없이 통과


def test_null_satisfies_protocol():
    assert isinstance(NullNotifier(), Notifier)


def test_windows_notifier_masks_and_swallows(monkeypatch):
    calls = {}

    def fake_run(args, **kwargs):
        calls["script"] = args

    monkeypatch.setattr("suno_browser_agent.notifications.windows.subprocess.run", fake_run)
    WindowsToastNotifier().notify("로그인 필요", "token=SECRET 확인")
    joined = " ".join(calls["script"])
    assert "SECRET" not in joined
    assert "token=***" in joined


def test_windows_notifier_swallows_errors(monkeypatch):
    def boom(args, **kwargs):
        raise OSError("no powershell")

    monkeypatch.setattr("suno_browser_agent.notifications.windows.subprocess.run", boom)
    WindowsToastNotifier().notify("t", "m")  # 예외 전파 안 됨
