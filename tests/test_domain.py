from datetime import datetime
from decimal import Decimal

import pytest

from reservation_service.domain.chargers import ACCharger, ChargerFactory, DCCharger
from reservation_service.domain.errors import InvalidTransitionError
from reservation_service.domain.pricing import FlatPricing, TimeOfUsePricing
from reservation_service.domain.reservation import Reservation
from reservation_service.domain.values import Money, TimeSlot


def slot(hour: int, minutes: int = 60) -> TimeSlot:
    return TimeSlot.starting_at(datetime(2026, 12, 22, hour, 0), minutes)


def new_reservation() -> Reservation:
    return Reservation("d1", "d1@example.com", "kadikoy-ac-1", slot(10), Money(Decimal("10")))


# --- value objects ---------------------------------------------------------------------------


def test_time_slots_overlap_only_when_they_share_time():
    assert slot(10).overlaps(TimeSlot.starting_at(datetime(2026, 12, 22, 10, 30), 60))
    assert not slot(10).overlaps(slot(11))  # 10:00-11:00 and 11:00-12:00 touch, no overlap


@pytest.mark.parametrize("minutes", [0, 20, 255])
def test_invalid_slot_lengths_are_rejected(minutes):
    with pytest.raises(ValueError):
        TimeSlot.starting_at(datetime(2026, 12, 22, 10, 0), minutes)


def test_money_is_rounded_to_two_decimals():
    assert Money(Decimal("10.005")).amount == Decimal("10.01")


# --- factory ---------------------------------------------------------------------------------


def test_factory_creates_the_right_charger_class():
    assert isinstance(ChargerFactory.create("ac", "c1", "s1"), ACCharger)
    assert isinstance(ChargerFactory.create("DC", "c2", "s1"), DCCharger)
    with pytest.raises(ValueError):
        ChargerFactory.create("plasma", "c3", "s1")


# --- state -----------------------------------------------------------------------------------


def test_happy_path_through_all_states():
    r = new_reservation()
    assert r.status == "PENDING"
    r.pay("lp_1")
    assert r.status == "CONFIRMED"
    r.check_in()
    assert r.status == "ACTIVE"
    r.complete()
    assert r.status == "COMPLETED"
    assert not r.blocks_charger


def test_invalid_transitions_raise():
    r = new_reservation()
    with pytest.raises(InvalidTransitionError):
        r.check_in()  # must pay first
    r.cancel()
    assert r.status == "CANCELLED"
    with pytest.raises(InvalidTransitionError):
        r.pay("lp_2")  # a cancelled reservation cannot be paid


def test_state_reports_allowed_actions():
    r = new_reservation()
    assert r.state.allows("pay") and r.state.allows("cancel")
    assert not r.state.allows("complete")


# --- strategy --------------------------------------------------------------------------------


def test_flat_pricing_uses_energy_times_price():
    charger = ChargerFactory.create("AC", "c1", "s1")  # 22 kW, 10 TRY/kWh
    # 1 hour x 22 kW x 0.8 = 17.6 kWh -> 176.00 TRY
    assert FlatPricing().price(charger, slot(10)).amount == Decimal("176.00")


def test_time_of_use_pricing_is_higher_at_peak_and_lower_at_night():
    charger = ChargerFactory.create("AC", "c1", "s1")
    tou = TimeOfUsePricing()
    assert tou.price(charger, slot(18)).amount == Decimal("228.80")  # x1.3
    assert tou.price(charger, slot(10)).amount == Decimal("176.00")  # x1.0
    assert tou.price(charger, slot(2)).amount == Decimal("140.80")  # x0.8
