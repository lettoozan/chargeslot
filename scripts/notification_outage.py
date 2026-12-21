"""Evaluate the quality attribute scenario from the report (Question 15).

The notification service is down (we point at a closed port). For three versions of the
notification call we create and pay 20 reservations and measure what the driver sees.

    uv run python scripts/notification_outage.py
"""

import statistics
import time
import warnings
from datetime import datetime, timedelta

warnings.filterwarnings("ignore", message="Using `httpx`")

from fastapi.testclient import TestClient

from reservation_service.application.events import EventPublisher
from reservation_service.application.notifications import NotifyDriver
from reservation_service.application.service import ReservationService
from reservation_service.domain.pricing import TimeOfUsePricing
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
from reservation_service.main import Container, create_app

DEAD_URL = "http://127.0.0.1:9"  # nothing listens here: connection refused
PAYMENTS = 20


def build(version: str) -> Container:
    http = HttpNotificationClient(DEAD_URL, timeout_s=2.0)
    breaker = CircuitBreaker(failure_threshold=3, reset_after_s=30)
    if version == "1. no protection":
        client = http
    elif version == "2. retry only":
        client = RetryingNotificationClient(http)
    else:
        client = OutboxNotificationClient(
            CircuitBreakerNotificationClient(RetryingNotificationClient(http), breaker)
        )
    events = EventPublisher()
    events.subscribe("reservation.confirmed", NotifyDriver(client))
    payments = FakeLegacyPayClient()
    service = ReservationService(
        InMemoryStationRepository(),
        InMemoryReservationRepository(),
        TimeOfUsePricing(),
        LegacyPayAdapter(payments),
        events,
    )
    outbox = (
        client if isinstance(client, OutboxNotificationClient) else OutboxNotificationClient(http)
    )
    return Container(service, outbox, breaker, None, payments)


def run(version: str) -> None:
    container = build(version)
    client = TestClient(create_app(container), raise_server_exceptions=False)
    start = datetime(2026, 12, 22, 0, 0)
    codes, durations = [], []
    for i in range(PAYMENTS):
        body = {
            "driver_id": f"d{i}",
            "driver_contact": f"d{i}@example.com",
            "charger_id": "kadikoy-ac-1",
            "start": (start + timedelta(hours=i)).isoformat(),
            "duration_minutes": 60,
        }
        rid = client.post("/v1/reservations", json=body).json()["id"]
        t0 = time.perf_counter()
        response = client.post(f"/v1/reservations/{rid}/pay", json={"card_token": "tok_visa"})
        durations.append(time.perf_counter() - t0)
        codes.append(response.status_code)
    ok = codes.count(200)
    charged = len(container.payments.charges)
    print(
        f"{version:<18} confirmed {ok:>2}/{PAYMENTS}  errors {PAYMENTS - ok:>2}  "
        f"cards charged {charged:>2}  median {statistics.median(durations) * 1000:6.0f} ms  "
        f"max {max(durations) * 1000:6.0f} ms  messages kept {len(container.outbox.pending):>2}"
    )


if __name__ == "__main__":
    print(f"Notification service down, {PAYMENTS} payments per version:\n")
    for version in ("1. no protection", "2. retry only", "3. final design"):
        run(version)
