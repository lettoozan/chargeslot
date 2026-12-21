# ADR-001: Split the system into a reservation service and a notification service

## Status

Accepted

## Context

ChargeSlot has two kinds of work. Booking, pricing and payment must follow strict rules (no
double booking, a card is charged once). Sending e-mails and SMS messages is simple, but it
depends on outside providers that can be slow or down, and it changes for different reasons
(new channels, new message texts). The course asks for at least two independently deployable
services, or a documented reason to stay with one.

## Decision

Build two FastAPI services. The **reservation service** owns stations, chargers, reservations and
payment. The **notification service** owns messages and channels. They talk synchronously over
HTTP/JSON: the reservation service calls `POST /v1/notifications`. Neither service reads the
other's data directly.

## Consequences

- Each service can be started, tested and changed on its own, and a problem in sending messages
  cannot corrupt reservation data.
- The call between them can now fail over the network. This needs a timeout, retries and a
  circuit breaker (see ADR-002), which a single service would not need.
- Running the system means starting two processes instead of one.
- We chose synchronous HTTP over a message broker (for example RabbitMQ) to keep the project
  small; the outbox in ADR-002 gives us the "deliver later" behaviour a broker would give.
