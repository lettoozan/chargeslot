"""In-memory storage behind the repository interfaces (see ADR-003).

A real database would be a new class implementing the same interface; nothing above this layer
would change.
"""

from threading import Lock

from reservation_service.application.ports import ReservationRepository, StationRepository
from reservation_service.domain.chargers import Charger, ChargerFactory, Station
from reservation_service.domain.errors import NotFoundError
from reservation_service.domain.reservation import Reservation


class InMemoryReservationRepository(ReservationRepository):
    def __init__(self) -> None:
        self._items: dict[str, Reservation] = {}
        self._lock = Lock()

    def add(self, reservation: Reservation) -> None:
        with self._lock:
            self._items[reservation.id] = reservation

    def get(self, reservation_id: str) -> Reservation:
        try:
            return self._items[reservation_id]
        except KeyError:
            raise NotFoundError(f"Reservation {reservation_id} not found.") from None

    def for_charger(self, charger_id: str) -> list[Reservation]:
        return [r for r in self._items.values() if r.charger_id == charger_id]


# Demo stations. Names and prices are invented for the course project.
SEED = [
    (
        "kadikoy",
        "Kadıköy Square",
        "Istanbul",
        [("kadikoy-ac-1", "AC"), ("kadikoy-ac-2", "AC"), ("kadikoy-dc-1", "DC")],
    ),
    ("bolu", "Bolu Highway Stop", "Bolu", [("bolu-dc-1", "DC"), ("bolu-dc-2", "DC")]),
]


class InMemoryStationRepository(StationRepository):
    def __init__(self, seed: list | None = None) -> None:
        self._stations: list[Station] = []
        for station_id, name, city, chargers in seed or SEED:
            station = Station(station_id, name, city)
            station.chargers = [
                ChargerFactory.create(kind, cid, station_id) for cid, kind in chargers
            ]
            self._stations.append(station)

    def all(self) -> list[Station]:
        return list(self._stations)

    def charger(self, charger_id: str) -> Charger:
        for station in self._stations:
            for charger in station.chargers:
                if charger.id == charger_id:
                    return charger
        raise NotFoundError(f"Charger {charger_id} not found.")
