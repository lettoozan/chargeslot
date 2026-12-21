from notification_service.domain import Notification


class InMemoryNotificationStore:
    def __init__(self) -> None:
        self._items: list[Notification] = []

    def add(self, notification: Notification) -> None:
        self._items.append(notification)

    def for_recipient(self, recipient: str | None = None) -> list[Notification]:
        return [n for n in self._items if recipient is None or n.recipient == recipient]
