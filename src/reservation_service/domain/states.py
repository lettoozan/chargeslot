"""State pattern for the reservation lifecycle.

    PENDING --pay--> CONFIRMED --check_in--> ACTIVE --complete--> COMPLETED
       |                 |
       +----cancel-------+----> CANCELLED

Each state class decides which actions are allowed. An action that is not allowed raises
InvalidTransitionError, so there is no long if/elif chain on a status string anywhere.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from reservation_service.domain.errors import InvalidTransitionError

if TYPE_CHECKING:
    from reservation_service.domain.reservation import Reservation


class ReservationState:
    name = "UNKNOWN"
    blocks_charger = False  # does this state keep the slot occupied?

    def allows(self, action: str) -> bool:
        """An action is allowed when this state class overrides its method."""
        return getattr(type(self), action) is not getattr(ReservationState, action)

    def pay(self, reservation: Reservation) -> None:
        raise InvalidTransitionError(self.name, "pay")

    def check_in(self, reservation: Reservation) -> None:
        raise InvalidTransitionError(self.name, "check_in")

    def complete(self, reservation: Reservation) -> None:
        raise InvalidTransitionError(self.name, "complete")

    def cancel(self, reservation: Reservation) -> None:
        raise InvalidTransitionError(self.name, "cancel")


class Pending(ReservationState):
    name = "PENDING"
    blocks_charger = True

    def pay(self, reservation: Reservation) -> None:
        reservation.move_to(Confirmed())

    def cancel(self, reservation: Reservation) -> None:
        reservation.move_to(Cancelled())


class Confirmed(ReservationState):
    name = "CONFIRMED"
    blocks_charger = True

    def check_in(self, reservation: Reservation) -> None:
        reservation.move_to(Active())

    def cancel(self, reservation: Reservation) -> None:
        reservation.move_to(Cancelled())


class Active(ReservationState):
    name = "ACTIVE"
    blocks_charger = True

    def complete(self, reservation: Reservation) -> None:
        reservation.move_to(Completed())


class Completed(ReservationState):
    name = "COMPLETED"


class Cancelled(ReservationState):
    name = "CANCELLED"
