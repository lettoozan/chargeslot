"""Strategy pattern for pricing a reservation.

The reservation service gets one PricingStrategy object and calls price(). Which rule is used is
decided once, at startup, so a new rule (for example a weekend discount) is a new class, and the
service itself does not change.
"""

from abc import ABC, abstractmethod
from decimal import Decimal

from reservation_service.domain.chargers import Charger
from reservation_service.domain.values import SLOT_STEP_MINUTES, Money, TimeSlot

# A car rarely draws the charger's full power for the whole slot, so we estimate 80%.
POWER_SHARE = Decimal("0.8")
BLOCK_HOURS = Decimal(SLOT_STEP_MINUTES) / Decimal(60)


def kwh_per_block(charger: Charger) -> Decimal:
    return charger.power_kw * POWER_SHARE * BLOCK_HOURS


class PricingStrategy(ABC):
    name: str

    @abstractmethod
    def price(self, charger: Charger, slot: TimeSlot) -> Money: ...


class FlatPricing(PricingStrategy):
    """Same price per kWh at every hour."""

    name = "flat"

    def price(self, charger: Charger, slot: TimeSlot) -> Money:
        blocks = len(slot.blocks())
        return Money(kwh_per_block(charger) * blocks * charger.price_per_kwh)


class TimeOfUsePricing(PricingStrategy):
    """Evening peak hours cost more, night hours cost less."""

    name = "time_of_use"
    PEAK_HOURS = range(17, 22)  # 17:00-21:59
    NIGHT_HOURS = range(0, 6)  # 00:00-05:59
    PEAK_FACTOR = Decimal("1.3")
    NIGHT_FACTOR = Decimal("0.8")

    def factor(self, hour: int) -> Decimal:
        if hour in self.PEAK_HOURS:
            return self.PEAK_FACTOR
        if hour in self.NIGHT_HOURS:
            return self.NIGHT_FACTOR
        return Decimal("1")

    def price(self, charger: Charger, slot: TimeSlot) -> Money:
        total = sum(
            (kwh_per_block(charger) * charger.price_per_kwh * self.factor(b.hour))
            for b in slot.blocks()
        )
        return Money(Decimal(total))


STRATEGIES: dict[str, type[PricingStrategy]] = {
    FlatPricing.name: FlatPricing,
    TimeOfUsePricing.name: TimeOfUsePricing,
}
