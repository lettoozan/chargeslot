from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from reservation_service.application.ports import NotificationClient, NotificationMessage
from reservation_service.infrastructure.notifications import (
    CircuitBreaker,
    NotificationUnavailableError,
)
from reservation_service.main import build_container, create_app


class FakeNotificationService(NotificationClient):
    """Stands in for the HTTP call. Set `down = True` to simulate an outage."""

    def __init__(self) -> None:
        self.sent: list[NotificationMessage] = []
        self.down = False
        self.calls = 0

    def send(self, message: NotificationMessage) -> None:
        self.calls += 1
        if self.down:
            raise NotificationUnavailableError("connection refused")
        self.sent.append(message)


@pytest.fixture
def fake_notifications() -> FakeNotificationService:
    return FakeNotificationService()


@pytest.fixture
def container(fake_notifications):
    return build_container(
        pricing="time_of_use",
        transport=fake_notifications,
        breaker=CircuitBreaker(failure_threshold=3, reset_after_s=30),
    )


@pytest.fixture
def client(container) -> TestClient:
    return TestClient(create_app(container))


def booking(**overrides) -> dict:
    body = {
        "driver_id": "driver-1",
        "driver_contact": "ayse@example.com",
        "charger_id": "kadikoy-ac-1",
        "start": datetime(2026, 12, 22, 18, 0).isoformat(),
        "duration_minutes": 60,
    }
    body.update(overrides)
    return body
