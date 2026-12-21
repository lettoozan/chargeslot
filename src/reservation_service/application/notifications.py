"""Observer that turns reservation events into messages for the notification service."""

from reservation_service.application.events import ReservationEvent
from reservation_service.application.ports import NotificationClient, NotificationMessage

TEMPLATES = {
    "reservation.confirmed": (
        "Your charging slot is confirmed",
        "Charger {charger} is yours from {start:%d %b %H:%M} to {end:%H:%M}. "
        "You paid {amount} {currency}.",
    ),
    "reservation.cancelled": (
        "Your charging slot is cancelled",
        "Your reservation for charger {charger} on {start:%d %b %H:%M} is cancelled.",
    ),
}


class NotifyDriver:
    def __init__(self, client: NotificationClient) -> None:
        self._client = client

    def __call__(self, event: ReservationEvent) -> None:
        subject, body = TEMPLATES[event.name]
        r = event.reservation
        self._client.send(
            NotificationMessage(
                recipient=r.driver_contact,
                subject=subject,
                body=body.format(
                    charger=r.charger_id,
                    start=r.slot.start,
                    end=r.slot.end,
                    amount=r.price.amount,
                    currency=r.price.currency,
                ),
                reservation_id=r.id,
            )
        )
