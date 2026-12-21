"""Quality attribute scenario (report, Question 15).

When the notification service is down, a driver who pays still gets a CONFIRMED reservation,
every payment answers in under one second, and the missed messages are sent once the service
is back.
"""

import time

from tests.conftest import booking


def test_bookings_still_work_when_notifications_are_down(client, container, fake_notifications):
    fake_notifications.down = True
    durations = []
    for i in range(10):
        rid = client.post(
            "/v1/reservations",
            json=booking(driver_id=f"d{i}", start=f"2026-12-22T{8 + i:02d}:00:00"),
        ).json()["id"]
        started = time.perf_counter()
        response = client.post(f"/v1/reservations/{rid}/pay", json={"card_token": "tok_visa"})
        durations.append(time.perf_counter() - started)
        assert response.status_code == 200
        assert response.json()["status"] == "CONFIRMED"

    assert max(durations) < 1.0
    assert container.breaker.state == "OPEN"
    assert client.get("/v1/outbox").json()["pending"] == 10

    # The service comes back: wait for the cooldown, then deliver what was kept.
    fake_notifications.down = False
    container.breaker.reset_after_s = 0
    assert client.post("/v1/outbox/flush").json() == {"sent": 10, "pending": 0, "circuit": "CLOSED"}
    assert len(fake_notifications.sent) == 10
