"""Use cases of the reservation service. Each public method is one thing a driver can do."""

from datetime import datetime
from threading import Lock

from reservation_service.application.events import EventPublisher, ReservationEvent
from reservation_service.application.ports import (
    PaymentGateway,
    ReservationRepository,
    StationRepository,
)
from reservation_service.domain.chargers import Station
from reservation_service.domain.errors import InvalidTransitionError, SlotUnavailableError
from reservation_service.domain.pricing import PricingStrategy
from reservation_service.domain.reservation import Reservation
from reservation_service.domain.values import TimeSlot


class ReservationService:
    def __init__(
        self,
        stations: StationRepository,
        reservations: ReservationRepository,
        pricing: PricingStrategy,
        payments: PaymentGateway,
        events: EventPublisher,
    ) -> None:
        self._stations = stations
        self._reservations = reservations
        self._pricing = pricing
        self._payments = payments
        self._events = events
        # One lock makes "check for overlap, then save" a single step, so two drivers can
        # never book the same charger for the same time (see ADR-002).
        self._booking_lock = Lock()

    def list_stations(self) -> list[Station]:
        return self._stations.all()

    def get(self, reservation_id: str) -> Reservation:
        return self._reservations.get(reservation_id)

    def create(
        self,
        driver_id: str,
        driver_contact: str,
        charger_id: str,
        start: datetime,
        minutes: int,
    ) -> Reservation:
        charger = self._stations.charger(charger_id)
        slot = TimeSlot.starting_at(start, minutes)
        with self._booking_lock:
            for other in self._reservations.for_charger(charger_id):
                if other.blocks_charger and other.slot.overlaps(slot):
                    raise SlotUnavailableError(
                        f"Charger {charger_id} is already booked from "
                        f"{other.slot.start:%H:%M} to {other.slot.end:%H:%M}."
                    )
            reservation = Reservation(
                driver_id=driver_id,
                driver_contact=driver_contact,
                charger_id=charger_id,
                slot=slot,
                price=self._pricing.price(charger, slot),
            )
            self._reservations.add(reservation)
        self._events.publish(ReservationEvent("reservation.created", reservation))
        return reservation

    def pay(self, reservation_id: str, card_token: str) -> Reservation:
        reservation = self._reservations.get(reservation_id)
        # Check the state first, so a card is never charged for a reservation that cannot be paid.
        if not reservation.state.allows("pay"):
            raise InvalidTransitionError(reservation.status, "pay")
        reference = self._payments.charge(reservation.driver_id, reservation.price, card_token)
        reservation.pay(reference)
        return self._save_and_publish(reservation, "reservation.confirmed")

    def check_in(self, reservation_id: str) -> Reservation:
        reservation = self._reservations.get(reservation_id)
        reservation.check_in()
        return self._save_and_publish(reservation, "reservation.checked_in")

    def complete(self, reservation_id: str) -> Reservation:
        reservation = self._reservations.get(reservation_id)
        reservation.complete()
        return self._save_and_publish(reservation, "reservation.completed")

    def cancel(self, reservation_id: str) -> Reservation:
        reservation = self._reservations.get(reservation_id)
        reservation.cancel()
        return self._save_and_publish(reservation, "reservation.cancelled")

    def _save_and_publish(self, reservation: Reservation, event_name: str) -> Reservation:
        self._reservations.add(reservation)
        self._events.publish(ReservationEvent(event_name, reservation))
        return reservation
