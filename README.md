# ChargeSlot

Book a time slot at an EV charger, pay for it, and get a confirmation. A small system built for
the *Software Design and Architecture* course at Istanbul Atlas University, to apply the course's
design principles, patterns and architecture ideas to one real domain.

The full project report is in [`reports/README.md`](reports/README.md).

## Design brief

**Problem.** At busy charging stations drivers arrive and find every charger taken. Operators
cannot plan their power or staff because they do not know who is coming. ChargeSlot lets a driver
reserve a charger for a time slot in advance.

**Main use cases**

1. A driver lists stations and their chargers (AC or DC).
2. A driver books a charger for 15 minutes to 4 hours and sees the price.
3. A driver pays; the reservation is confirmed and a confirmation message is sent.
4. A driver checks in, charges and completes, or cancels before checking in.

**Quality attributes that matter most**

| Attribute | What it means here |
| --- | --- |
| Consistency | A charger is never booked twice for the same time. |
| Availability | A payment is confirmed even when the notification service is down. |
| Modifiability | A new price rule, charger type or payment provider is a new class, not an edit. |
| Testability | Business rules can be tested without a web server, database or network. |

## Architecture in one picture

![Container diagram](reports/figures/containers.png)

Two FastAPI services. Inside the reservation service the code is layered:
`api` → `application` → `domain`, and `infrastructure` implements the interfaces (ports) that the
application layer defines. See the [ADRs](docs/adr/) for the main decisions.

| Pattern | Where | Problem it solves |
| --- | --- | --- |
| State | `domain/states.py` | Which actions a reservation allows in each status |
| Strategy | `domain/pricing.py` | Swappable price rules (flat, time-of-use) |
| Factory | `domain/chargers.py` | Create AC or DC chargers by kind |
| Observer | `application/events.py` | Notify and audit without the use case knowing who listens |
| Adapter | `infrastructure/payment.py` | Use a payment SDK with a different interface |
| Decorator | `infrastructure/notifications.py` | Add retry, circuit breaker and outbox to the HTTP call |

## Run it

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run notification-service          # terminal 1, http://localhost:8002/docs
uv run reservation-service           # terminal 2, http://localhost:8001/docs
uv run pytest                        # 32 tests
uv run python scripts/notification_outage.py   # the quality scenario from the report
```

Settings (environment variables): `NOTIFICATION_URL` (default `http://localhost:8002`),
`PRICING` (`time_of_use` or `flat`), `PORT`.

## Try it

```bash
curl -s localhost:8001/v1/stations
curl -s -X POST localhost:8001/v1/reservations -H 'content-type: application/json' \
  -d '{"driver_id":"driver-42","driver_contact":"ayse@example.com","charger_id":"kadikoy-dc-1","start":"2026-12-22T18:00:00","duration_minutes":60}'
curl -s -X POST localhost:8001/v1/reservations/<id>/pay -H 'content-type: application/json' \
  -d '{"card_token":"tok_visa"}'           # "tok_declined" simulates a refused card
curl -s "localhost:8002/v1/notifications?recipient=ayse@example.com"
```

To see the resilience patterns, stop the notification service, pay for a few reservations, look at
`GET /v1/outbox`, start the service again, wait 30 seconds and call `POST /v1/outbox/flush`.

## Project structure

```
src/
  reservation_service/
    api/             routes and request/response models (HTTP only)
    application/     use cases, ports (interfaces), events and observers
    domain/          Reservation and its states, TimeSlot, Money, pricing, chargers
    infrastructure/  in-memory repositories, payment adapter, notification clients
    main.py          composition root: connects the concrete classes
  notification_service/
    domain.py, store.py, main.py
tests/               32 tests: domain, adapter, resilience, both APIs, quality scenario
scripts/             notification_outage.py (evaluation of the quality scenario)
docs/adr/            architecture decision records
docs/solid-refactor.md
docs/diagrams/       Graphviz sources of the diagrams
reports/             course report and figures
```

All names, stations and prices are invented for the course; no real company data is used.
