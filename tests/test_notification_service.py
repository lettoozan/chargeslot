from fastapi.testclient import TestClient

from notification_service.main import create_app


def test_send_and_list_notifications():
    client = TestClient(create_app())
    body = {
        "recipient": "ayse@example.com",
        "subject": "Hi",
        "body": "Text",
        "reservation_id": "r1",
    }
    response = client.post("/v1/notifications", json=body)
    assert response.status_code == 202
    assert response.json()["status"] == "SENT"
    listed = client.get("/v1/notifications", params={"recipient": "ayse@example.com"}).json()
    assert len(listed) == 1


def test_unknown_channel_is_rejected():
    client = TestClient(create_app())
    body = {
        "recipient": "a@b.c",
        "subject": "Hi",
        "body": "x",
        "reservation_id": "r1",
        "channel": "pigeon",
    }
    assert client.post("/v1/notifications", json=body).status_code == 422
