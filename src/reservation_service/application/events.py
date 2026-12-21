"""Observer pattern: the reservation use cases publish events, and any number of handlers react.

The service does not know who listens. Today a notification handler and an audit log subscribe;
an invoice handler could subscribe tomorrow without touching the service.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from reservation_service.domain.reservation import Reservation


@dataclass(frozen=True)
class ReservationEvent:
    name: str  # "reservation.confirmed", "reservation.cancelled", ...
    reservation: Reservation
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


Handler = Callable[[ReservationEvent], None]


class EventPublisher:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Handler) -> None:
        self._handlers[event_name].append(handler)

    def publish(self, event: ReservationEvent) -> None:
        for handler in self._handlers[event.name]:
            handler(event)


class AuditLog:
    """A second observer: keeps a simple history of every event (shown at /v1/audit)."""

    def __init__(self) -> None:
        self.entries: list[dict[str, str]] = []

    def __call__(self, event: ReservationEvent) -> None:
        self.entries.append(
            {
                "event": event.name,
                "reservation_id": event.reservation.id,
                "status": event.reservation.status,
                "at": event.occurred_at.isoformat(timespec="seconds"),
            }
        )
