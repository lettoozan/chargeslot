"""Request and response models: the public contract of the reservation service (version v1)."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from reservation_service.domain.chargers import Charger, Station
from reservation_service.domain.reservation import Reservation


class ReservationIn(BaseModel):
    driver_id: str = Field(min_length=1, max_length=64, examples=["driver-42"])
    driver_contact: str = Field(min_length=3, max_length=120, examples=["ayse@example.com"])
    charger_id: str = Field(examples=["kadikoy-dc-1"])
    start: datetime = Field(examples=["2026-12-22T18:00:00"])
    duration_minutes: int = Field(ge=15, le=240, multiple_of=15, examples=[60])


class PaymentIn(BaseModel):
    card_token: str = Field(min_length=3, examples=["tok_visa"])


class MoneyOut(BaseModel):
    amount: Decimal
    currency: str


class ReservationOut(BaseModel):
    id: str
    driver_id: str
    charger_id: str
    start: datetime
    end: datetime
    status: str
    price: MoneyOut
    payment_reference: str | None

    @classmethod
    def of(cls, r: Reservation) -> "ReservationOut":
        return cls(
            id=r.id,
            driver_id=r.driver_id,
            charger_id=r.charger_id,
            start=r.slot.start,
            end=r.slot.end,
            status=r.status,
            price=MoneyOut(amount=r.price.amount, currency=r.price.currency),
            payment_reference=r.payment_reference,
        )


class ChargerOut(BaseModel):
    id: str
    kind: str
    power_kw: Decimal
    price_per_kwh: Decimal

    @classmethod
    def of(cls, c: Charger) -> "ChargerOut":
        return cls(id=c.id, kind=c.kind, power_kw=c.power_kw, price_per_kwh=c.price_per_kwh)


class StationOut(BaseModel):
    id: str
    name: str
    city: str
    chargers: list[ChargerOut]

    @classmethod
    def of(cls, s: Station) -> "StationOut":
        return cls(
            id=s.id, name=s.name, city=s.city, chargers=[ChargerOut.of(c) for c in s.chargers]
        )
