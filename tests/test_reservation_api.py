from tests.conftest import booking


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_list_stations_shows_chargers_from_the_factory(client):
    stations = client.get("/v1/stations").json()
    kinds = {c["kind"] for s in stations for c in s["chargers"]}
    assert kinds == {"AC", "DC"}


def test_create_reservation_returns_201_with_peak_price(client):
    response = client.post("/v1/reservations", json=booking())
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "PENDING"
    assert body["price"] == {"amount": "228.80", "currency": "TRY"}  # 18:00 is peak


def test_overlapping_reservation_is_rejected_with_409(client):
    client.post("/v1/reservations", json=booking())
    response = client.post(
        "/v1/reservations", json=booking(driver_id="driver-2", start="2026-12-22T18:30:00")
    )
    assert response.status_code == 409


def test_cancelled_reservation_frees_the_slot(client):
    rid = client.post("/v1/reservations", json=booking()).json()["id"]
    client.post(f"/v1/reservations/{rid}/cancel")
    assert client.post("/v1/reservations", json=booking(driver_id="driver-2")).status_code == 201


def test_full_lifecycle_and_confirmation_message(client, fake_notifications):
    rid = client.post("/v1/reservations", json=booking()).json()["id"]
    paid = client.post(f"/v1/reservations/{rid}/pay", json={"card_token": "tok_visa"}).json()
    assert paid["status"] == "CONFIRMED" and paid["payment_reference"].startswith("lp_")
    assert client.post(f"/v1/reservations/{rid}/check-in").json()["status"] == "ACTIVE"
    assert client.post(f"/v1/reservations/{rid}/complete").json()["status"] == "COMPLETED"
    assert fake_notifications.sent[0].subject == "Your charging slot is confirmed"
    events = [e["event"] for e in client.get("/v1/audit").json()]
    assert events == [
        "reservation.created",
        "reservation.confirmed",
        "reservation.checked_in",
        "reservation.completed",
    ]


def test_invalid_transition_returns_409(client):
    rid = client.post("/v1/reservations", json=booking()).json()["id"]
    response = client.post(f"/v1/reservations/{rid}/check-in")
    assert response.status_code == 409
    assert "PENDING" in response.json()["detail"]


def test_paying_twice_does_not_charge_the_card_twice(client, container):
    rid = client.post("/v1/reservations", json=booking()).json()["id"]
    client.post(f"/v1/reservations/{rid}/pay", json={"card_token": "tok_visa"})
    second = client.post(f"/v1/reservations/{rid}/pay", json={"card_token": "tok_visa"})
    assert second.status_code == 409
    assert len(container.payments.charges) == 1


def test_declined_card_returns_402_and_keeps_reservation_pending(client):
    rid = client.post("/v1/reservations", json=booking()).json()["id"]
    response = client.post(f"/v1/reservations/{rid}/pay", json={"card_token": "tok_declined"})
    assert response.status_code == 402
    assert client.get(f"/v1/reservations/{rid}").json()["status"] == "PENDING"


def test_unknown_ids_return_404(client):
    assert client.get("/v1/reservations/nope").status_code == 404
    assert client.post("/v1/reservations", json=booking(charger_id="nope")).status_code == 404


def test_bad_duration_is_rejected_with_422(client):
    assert client.post("/v1/reservations", json=booking(duration_minutes=20)).status_code == 422


def test_index_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "ChargeSlot" in response.text and "/v1/reservations" in response.text
