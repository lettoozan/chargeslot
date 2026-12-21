"""Calling the notification service, with resilience added as Decorators.

The real call is HttpNotificationClient (with a timeout). Each decorator wraps a
NotificationClient and adds one behaviour, so they can be stacked in main.py:

    Outbox( CircuitBreaker( Retrying( Http ) ) )

- RetryingNotificationClient: retries a failed call with exponential backoff (tenacity).
- CircuitBreakerNotificationClient: after repeated failures, stops calling for a cooldown period
  and fails immediately (no more waiting on a dead service).
- OutboxNotificationClient: if delivery still fails, keeps the message and sends it later, so a
  notification outage never breaks a booking (see ADR-002).
"""

import time
from collections.abc import Callable
from dataclasses import asdict

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from reservation_service.application.ports import NotificationClient, NotificationMessage


class NotificationUnavailableError(Exception):
    """The message could not be delivered right now."""


class HttpNotificationClient(NotificationClient):
    def __init__(self, base_url: str, timeout_s: float = 2.0, http: httpx.Client | None = None):
        self._http = http or httpx.Client(base_url=base_url, timeout=timeout_s, trust_env=False)

    def send(self, message: NotificationMessage) -> None:
        try:
            response = self._http.post("/v1/notifications", json=asdict(message))
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise NotificationUnavailableError(str(exc)) from exc


class NotificationClientDecorator(NotificationClient):
    def __init__(self, inner: NotificationClient) -> None:
        self._inner = inner

    def send(self, message: NotificationMessage) -> None:
        self._inner.send(message)


class RetryingNotificationClient(NotificationClientDecorator):
    def __init__(
        self,
        inner: NotificationClient,
        attempts: int = 3,
        min_wait_s: float = 0.2,
        max_wait_s: float = 1.0,
    ) -> None:
        super().__init__(inner)
        self._send_with_retry = retry(
            retry=retry_if_exception_type(NotificationUnavailableError),
            stop=stop_after_attempt(attempts),
            wait=wait_exponential(multiplier=min_wait_s, min=min_wait_s, max=max_wait_s),
            reraise=True,
        )(inner.send)

    def send(self, message: NotificationMessage) -> None:
        self._send_with_retry(message)


class CircuitBreaker:
    """CLOSED -> (failures reach threshold) -> OPEN -> (cooldown passes) -> HALF_OPEN.

    In HALF_OPEN one trial call is allowed: success closes the circuit, failure opens it again.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        reset_after_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.reset_after_s = reset_after_s
        self._clock = clock
        self.state = "CLOSED"
        self.failures = 0
        self._opened_at = 0.0

    def allow_call(self) -> bool:
        if self.state == "OPEN" and self._clock() - self._opened_at >= self.reset_after_s:
            self.state = "HALF_OPEN"
        return self.state != "OPEN"

    def record_success(self) -> None:
        self.state = "CLOSED"
        self.failures = 0

    def record_failure(self) -> None:
        self.failures += 1
        if self.state == "HALF_OPEN" or self.failures >= self.failure_threshold:
            self.state = "OPEN"
            self._opened_at = self._clock()


class CircuitBreakerNotificationClient(NotificationClientDecorator):
    def __init__(self, inner: NotificationClient, breaker: CircuitBreaker) -> None:
        super().__init__(inner)
        self.breaker = breaker

    def send(self, message: NotificationMessage) -> None:
        if not self.breaker.allow_call():
            raise NotificationUnavailableError("Circuit open: notification service is down.")
        try:
            self._inner.send(message)
        except NotificationUnavailableError:
            self.breaker.record_failure()
            raise
        self.breaker.record_success()


class OutboxNotificationClient(NotificationClientDecorator):
    def __init__(self, inner: NotificationClient) -> None:
        super().__init__(inner)
        self.pending: list[NotificationMessage] = []

    def send(self, message: NotificationMessage) -> None:
        try:
            self._inner.send(message)
        except NotificationUnavailableError:
            self.pending.append(message)  # deliver later instead of failing the booking

    def flush(self) -> int:
        """Try to deliver every waiting message again. Returns how many were sent."""
        waiting, self.pending = self.pending, []
        sent = 0
        for message in waiting:
            try:
                self._inner.send(message)
                sent += 1
            except NotificationUnavailableError:
                self.pending.append(message)
        return sent
