"""Notification context: it knows recipients, channels and messages, and nothing about chargers."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4


@dataclass
class Notification:
    recipient: str
    channel: str
    subject: str
    body: str
    reservation_id: str
    id: str = field(default_factory=lambda: uuid4().hex[:12])
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    status: str = "SENT"


class Channel:
    """A delivery channel. Real e-mail and SMS providers are out of scope, so we only log."""

    name = "base"

    def deliver(self, notification: Notification) -> None:
        print(f"[{self.name}] to {notification.recipient}: {notification.subject}")


class EmailChannel(Channel):
    name = "email"


class SmsChannel(Channel):
    name = "sms"


CHANNELS: dict[str, Channel] = {c.name: c for c in (EmailChannel(), SmsChannel())}
