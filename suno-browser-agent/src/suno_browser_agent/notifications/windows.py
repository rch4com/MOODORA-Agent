"""Windows 토스트 알림 (프로덕션 의존성 없이 PowerShell 셸아웃).

제목·메시지는 mask_text를 통과시켜 토큰·이메일 누출을 막는다.
PowerShell 실패는 삼킨다 — 알림 실패가 워크플로를 중단시키지 않는다.
"""

import subprocess

from suno_browser_agent.core.security import mask_text

_TEMPLATE = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications,"
    " ContentType=WindowsRuntime] > $null; "
    "$t=[Windows.UI.Notifications.ToastNotificationManager]::"
    "GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
    "$n=$t.GetElementsByTagName('text'); "
    "$n.Item(0).AppendChild($t.CreateTextNode('{title}')) > $null; "
    "$n.Item(1).AppendChild($t.CreateTextNode('{message}')) > $null; "
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier"
    "('MySuno Browser Agent').Show("
    "[Windows.UI.Notifications.ToastNotification]::new($t))"
)


def _sanitize(text: str) -> str:
    return mask_text(text).replace("'", " ").replace("\n", " ")[:200]


class WindowsToastNotifier:
    def notify(self, title: str, message: str) -> None:
        script = _TEMPLATE.format(
            title=_sanitize(title), message=_sanitize(message)
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                timeout=10,
                capture_output=True,
            )
        except Exception:  # noqa: BLE001 - 알림 실패는 워크플로를 막지 않는다
            return None
