import os

from suno_browser_agent.notifications.base import Notifier
from suno_browser_agent.notifications.null import NullNotifier


def build_notifier() -> Notifier:
    if os.name == "nt":
        from suno_browser_agent.notifications.windows import WindowsToastNotifier

        return WindowsToastNotifier()
    return NullNotifier()
