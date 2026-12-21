"""Value objects: defined only by their values, immutable, no identity."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

SLOT_STEP_MINUTES = 15
MAX_SLOT_MINUTES = 240


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str = "TRY"

    def __post_init__(self) -> None:
        if self.amount < 0:
            raise ValueError("Money cannot be negative.")
        rounded = self.amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        object.__setattr__(self, "amount", rounded)


@dataclass(frozen=True)
class TimeSlot:
    """A booked period on one charger, in 15-minute steps, at most 4 hours."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError("A time slot must end after it starts.")
        if self.minutes % SLOT_STEP_MINUTES != 0:
            raise ValueError("A time slot must be a multiple of 15 minutes.")
        if self.minutes > MAX_SLOT_MINUTES:
            raise ValueError("A time slot can be at most 4 hours.")

    @classmethod
    def starting_at(cls, start: datetime, minutes: int) -> "TimeSlot":
        return cls(start, start + timedelta(minutes=minutes))

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    def overlaps(self, other: "TimeSlot") -> bool:
        return self.start < other.end and other.start < self.end

    def blocks(self) -> list[datetime]:
        """Start time of every 15-minute block in the slot (used by time-of-use pricing)."""
        step = timedelta(minutes=SLOT_STEP_MINUTES)
        return [self.start + i * step for i in range(self.minutes // SLOT_STEP_MINUTES)]
