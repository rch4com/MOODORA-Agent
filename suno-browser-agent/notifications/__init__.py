import os

from notifications.base import Notifier
from notifications.null import NullNotifier


def build_notifier() -> Notifier:
    if os.name == "nt":
        from notifications.windows import WindowsToastNotifier

        return WindowsToastNotifier()
    return NullNotifier()
