"""Composition root: the one place that picks concrete classes and connects them."""

import os
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from reservation_service.api.routes import router
from reservation_service.application.events import AuditLog, EventPublisher
from reservation_service.application.notifications import NotifyDriver
from reservation_service.application.ports import NotificationClient
from reservation_service.application.service import ReservationService
from reservation_service.domain.errors import (
    InvalidTransitionError,
    NotFoundError,
    PaymentDeclinedError,
    SlotUnavailableError,
)
from reservation_service.domain.pricing import STRATEGIES
from reservation_service.infrastructure.notifications import (
    CircuitBreaker,
    CircuitBreakerNotificationClient,
    HttpNotificationClient,
    OutboxNotificationClient,
    RetryingNotificationClient,
)
from reservation_service.infrastructure.payment import FakeLegacyPayClient, LegacyPayAdapter
from reservation_service.infrastructure.repositories import (
    InMemoryReservationRepository,
    InMemoryStationRepository,
)


@dataclass
class Container:
    service: ReservationService
    outbox: OutboxNotificationClient
    breaker: CircuitBreaker
    audit: AuditLog
    payments: FakeLegacyPayClient


def build_container(
    notification_url: str | None = None,
    pricing: str | None = None,
    transport: NotificationClient | None = None,
    breaker: CircuitBreaker | None = None,
) -> Container:
    url = notification_url or os.getenv("NOTIFICATION_URL", "http://localhost:8002")
    strategy = STRATEGIES[pricing or os.getenv("PRICING", "time_of_use")]()

    breaker = breaker or CircuitBreaker(failure_threshold=3, reset_after_s=30)
    http = transport or HttpNotificationClient(url, timeout_s=2.0)
    outbox = OutboxNotificationClient(
        CircuitBreakerNotificationClient(RetryingNotificationClient(http), breaker)
    )

    audit = AuditLog()
    events = EventPublisher()
    notify = NotifyDriver(outbox)
    events.subscribe("reservation.confirmed", notify)
    events.subscribe("reservation.cancelled", notify)
    for name in ("created", "confirmed", "checked_in", "completed", "cancelled"):
        events.subscribe(f"reservation.{name}", audit)

    payments = FakeLegacyPayClient()
    service = ReservationService(
        stations=InMemoryStationRepository(),
        reservations=InMemoryReservationRepository(),
        pricing=strategy,
        payments=LegacyPayAdapter(payments),
        events=events,
    )
    return Container(service, outbox, breaker, audit, payments)


ERROR_STATUS = {
    NotFoundError: 404,
    SlotUnavailableError: 409,
    InvalidTransitionError: 409,
    PaymentDeclinedError: 402,
    ValueError: 422,
}


def create_app(container: Container | None = None) -> FastAPI:
    app = FastAPI(title="ChargeSlot reservation service", version="1.0")
    app.state.container = container or build_container()
    app.include_router(router)

    for error_type, status in ERROR_STATUS.items():

        def handler(request: Request, exc: Exception, status: int = status) -> JSONResponse:
            return JSONResponse(status_code=status, content={"detail": str(exc)})

        app.add_exception_handler(error_type, handler)
    return app


def run() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8001")))
