"""The Reservation aggregate: the only way to change a reservation is through its methods."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from reservation_service.domain.states import Pending, ReservationState
from reservation_service.domain.values import Money, TimeSlot


@dataclass
class Reservation:
    driver_id: str
    driver_contact: str
    charger_id: str
    slot: TimeSlot
    price: Money
    id: str = field(default_factory=lambda: uuid4().hex[:12])
    state: ReservationState = field(default_factory=Pending)
    payment_reference: str | None = None

    @property
    def status(self) -> str:
        return self.state.name

    @property
    def blocks_charger(self) -> bool:
        return self.state.blocks_charger

    def pay(self, payment_reference: str) -> None:
        self.state.pay(self)
        self.payment_reference = payment_reference

    def check_in(self) -> None:
        self.state.check_in(self)

    def complete(self) -> None:
        self.state.complete(self)

    def cancel(self) -> None:
        self.state.cancel(self)

    def move_to(self, state: ReservationState) -> None:
        """Called only by the state objects."""
        self.state = state
