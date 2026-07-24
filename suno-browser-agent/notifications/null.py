"""비Windows·테스트용 no-op 알림."""


class NullNotifier:
    def notify(self, title: str, message: str) -> None:
        return None
