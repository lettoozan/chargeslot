"""Interfaces (ports) the application layer depends on.

Dependency Inversion: the use cases depend on these abstractions; the infrastructure layer
provides the concrete classes, and main.py plugs them in.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from reservation_service.domain.chargers import Charger, Station
from reservation_service.domain.reservation import Reservation
from reservation_service.domain.values import Money


class ReservationRepository(ABC):
    @abstractmethod
    def add(self, reservation: Reservation) -> None: ...

    @abstractmethod
    def get(self, reservation_id: str) -> Reservation: ...

    @abstractmethod
    def for_charger(self, charger_id: str) -> list[Reservation]: ...


class StationRepository(ABC):
    @abstractmethod
    def all(self) -> list[Station]: ...

    @abstractmethod
    def charger(self, charger_id: str) -> Charger: ...


class PaymentGateway(ABC):
    @abstractmethod
    def charge(self, customer_id: str, amount: Money, card_token: str) -> str:
        """Charge the amount and return a payment reference, or raise PaymentDeclinedError."""


@dataclass(frozen=True)
class NotificationMessage:
    recipient: str
    subject: str
    body: str
    reservation_id: str
    channel: str = "email"


class NotificationClient(ABC):
    @abstractmethod
    def send(self, message: NotificationMessage) -> None:
        """Deliver the message, or raise an exception if it could not be delivered."""
