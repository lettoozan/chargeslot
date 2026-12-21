"""Errors the domain can raise. The API layer maps each one to an HTTP status code."""


class DomainError(Exception):
    """Base class for every business rule violation."""


class NotFoundError(DomainError):
    """A station, charger or reservation id does not exist."""


class SlotUnavailableError(DomainError):
    """The requested time slot overlaps another reservation on the same charger."""


class InvalidTransitionError(DomainError):
    """The reservation cannot do this action in its current state."""

    def __init__(self, status: str, action: str) -> None:
        super().__init__(f"A {status} reservation cannot {action.replace('_', '-')}.")
        self.status = status
        self.action = action


class PaymentDeclinedError(DomainError):
    """The payment provider refused the charge."""
