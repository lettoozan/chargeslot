"""Chargers and the factory that creates them.

Factory pattern: the rest of the code asks for a charger by its kind ("AC" or "DC") and never
names a concrete class. Adding a new kind (for example an "HPC" ultra-fast charger) means one new
subclass and one line in the registry, without editing the code that uses chargers.
"""

from abc import ABC
from dataclasses import dataclass, field
from decimal import Decimal

from reservation_service.domain.errors import NotFoundError


class Charger(ABC):
    kind: str
    power_kw: Decimal
    price_per_kwh: Decimal  # illustrative prices, not real tariffs

    def __init__(self, charger_id: str, station_id: str) -> None:
        self.id = charger_id
        self.station_id = station_id


class ACCharger(Charger):
    kind = "AC"
    power_kw = Decimal("22")
    price_per_kwh = Decimal("10.00")


class DCCharger(Charger):
    kind = "DC"
    power_kw = Decimal("120")
    price_per_kwh = Decimal("15.00")


class ChargerFactory:
    _registry: dict[str, type[Charger]] = {"AC": ACCharger, "DC": DCCharger}

    @classmethod
    def create(cls, kind: str, charger_id: str, station_id: str) -> Charger:
        try:
            charger_class = cls._registry[kind.upper()]
        except KeyError:
            raise ValueError(f"Unknown charger kind: {kind}") from None
        return charger_class(charger_id, station_id)

    @classmethod
    def register(cls, kind: str, charger_class: type[Charger]) -> None:
        cls._registry[kind.upper()] = charger_class


@dataclass
class Station:
    id: str
    name: str
    city: str
    chargers: list[Charger] = field(default_factory=list)

    def charger(self, charger_id: str) -> Charger:
        for charger in self.chargers:
            if charger.id == charger_id:
                return charger
        raise NotFoundError(f"Charger {charger_id} not found.")
