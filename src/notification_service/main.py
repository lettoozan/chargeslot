"""Notification service: one small FastAPI app with its own data."""

import os
from datetime import datetime
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from notification_service.domain import CHANNELS, Notification
from notification_service.store import InMemoryNotificationStore


class NotificationIn(BaseModel):
    recipient: str = Field(min_length=3, max_length=120)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=2000)
    reservation_id: str
    channel: Literal["email", "sms"] = "email"


class NotificationOut(BaseModel):
    id: str
    recipient: str
    channel: str
    subject: str
    reservation_id: str
    status: str
    created_at: datetime


def create_app() -> FastAPI:
    app = FastAPI(title="ChargeSlot notification service", version="1.0")
    store = InMemoryNotificationStore()

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": "notification"}

    @app.post("/v1/notifications", response_model=NotificationOut, status_code=202)
    def send(body: NotificationIn):
        notification = Notification(**body.model_dump())
        CHANNELS[notification.channel].deliver(notification)
        store.add(notification)
        return NotificationOut(**notification.__dict__)

    @app.get("/v1/notifications", response_model=list[NotificationOut])
    def list_notifications(recipient: str | None = None):
        return [NotificationOut(**n.__dict__) for n in store.for_recipient(recipient)]

    return app


def run() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8002")))
