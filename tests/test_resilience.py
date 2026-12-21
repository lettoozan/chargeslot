import httpx
import pytest

from reservation_service.application.ports import NotificationMessage
from reservation_service.infrastructure.notifications import (
    CircuitBreaker,
    CircuitBreakerNotificationClient,
    HttpNotificationClient,
    NotificationUnavailableError,
    OutboxNotificationClient,
    RetryingNotificationClient,
)

MESSAGE = NotificationMessage("ayse@example.com", "Hello", "Body", "r1")


def flaky_http(failures: int) -> tuple[HttpNotificationClient, list[int]]:
    """An HTTP client whose first `failures` calls get a connection error."""
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) <= failures:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(202, json={"id": "n1"})

    http = httpx.Client(base_url="http://notification", transport=httpx.MockTransport(handler))
    return HttpNotificationClient("http://notification", http=http), calls


def test_retry_succeeds_after_two_transient_failures():
    http, calls = flaky_http(failures=2)
    RetryingNotificationClient(http, attempts=3, min_wait_s=0.01, max_wait_s=0.02).send(MESSAGE)
    assert len(calls) == 3


def test_retry_gives_up_after_the_last_attempt():
    http, calls = flaky_http(failures=10)
    with pytest.raises(NotificationUnavailableError):
        RetryingNotificationClient(http, attempts=3, min_wait_s=0.01, max_wait_s=0.02).send(MESSAGE)
    assert len(calls) == 3


def test_circuit_opens_after_threshold_and_then_fails_fast():
    now = [0.0]
    breaker = CircuitBreaker(failure_threshold=2, reset_after_s=30, clock=lambda: now[0])
    http, calls = flaky_http(failures=100)
    client = CircuitBreakerNotificationClient(http, breaker)
    for _ in range(2):
        with pytest.raises(NotificationUnavailableError):
            client.send(MESSAGE)
    assert breaker.state == "OPEN"
    with pytest.raises(NotificationUnavailableError):
        client.send(MESSAGE)
    assert len(calls) == 2  # the third call never reached the network


def test_circuit_half_opens_after_cooldown_and_closes_on_success():
    now = [0.0]
    breaker = CircuitBreaker(failure_threshold=1, reset_after_s=30, clock=lambda: now[0])
    http, _ = flaky_http(failures=1)
    client = CircuitBreakerNotificationClient(http, breaker)
    with pytest.raises(NotificationUnavailableError):
        client.send(MESSAGE)
    assert breaker.state == "OPEN"
    now[0] = 31.0
    client.send(MESSAGE)  # trial call succeeds
    assert breaker.state == "CLOSED"


def test_outbox_keeps_messages_during_an_outage_and_sends_them_later():
    http, calls = flaky_http(failures=1)
    outbox = OutboxNotificationClient(http)
    outbox.send(MESSAGE)  # fails, but does not raise
    assert len(outbox.pending) == 1
    assert outbox.flush() == 1
    assert outbox.pending == []
