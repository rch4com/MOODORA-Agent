"""알림 서비스 계약. 승인·개입·완료/실패를 사용자에게 알린다."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class Notifier(Protocol):
    def notify(self, title: str, message: str) -> None: ...
