"""HTTP endpoints. They only translate HTTP to use-case calls and back; no business rules here."""

from importlib.resources import files

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from reservation_service.api.schemas import PaymentIn, ReservationIn, ReservationOut, StationOut

router = APIRouter()

# Demo web page (one static HTML file with JavaScript) that calls the same /v1 endpoints.
INDEX_HTML = (files("reservation_service") / "static" / "index.html").read_text(encoding="utf-8")


def _container(request: Request):
    return request.app.state.container


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index() -> str:
    return INDEX_HTML


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "reservation"}


@router.get("/v1/stations", response_model=list[StationOut])
def list_stations(request: Request):
    return [StationOut.of(s) for s in _container(request).service.list_stations()]


@router.post("/v1/reservations", response_model=ReservationOut, status_code=201)
def create_reservation(body: ReservationIn, request: Request):
    reservation = _container(request).service.create(
        driver_id=body.driver_id,
        driver_contact=body.driver_contact,
        charger_id=body.charger_id,
        start=body.start,
        minutes=body.duration_minutes,
    )
    return ReservationOut.of(reservation)


@router.get("/v1/reservations/{reservation_id}", response_model=ReservationOut)
def get_reservation(reservation_id: str, request: Request):
    return ReservationOut.of(_container(request).service.get(reservation_id))


@router.post("/v1/reservations/{reservation_id}/pay", response_model=ReservationOut)
def pay(reservation_id: str, body: PaymentIn, request: Request):
    return ReservationOut.of(_container(request).service.pay(reservation_id, body.card_token))


@router.post("/v1/reservations/{reservation_id}/check-in", response_model=ReservationOut)
def check_in(reservation_id: str, request: Request):
    return ReservationOut.of(_container(request).service.check_in(reservation_id))


@router.post("/v1/reservations/{reservation_id}/complete", response_model=ReservationOut)
def complete(reservation_id: str, request: Request):
    return ReservationOut.of(_container(request).service.complete(reservation_id))


@router.post("/v1/reservations/{reservation_id}/cancel", response_model=ReservationOut)
def cancel(reservation_id: str, request: Request):
    return ReservationOut.of(_container(request).service.cancel(reservation_id))


@router.get("/v1/outbox")
def outbox_status(request: Request) -> dict:
    c = _container(request)
    return {"pending": len(c.outbox.pending), "circuit": c.breaker.state}


@router.post("/v1/outbox/flush")
def flush_outbox(request: Request) -> dict:
    c = _container(request)
    sent = c.outbox.flush()
    return {"sent": sent, "pending": len(c.outbox.pending), "circuit": c.breaker.state}


@router.get("/v1/audit")
def audit(request: Request) -> list[dict]:
    return _container(request).audit.entries
