# ADR-002: Bookings are strongly consistent, notifications are eventually consistent

## Status

Accepted

## Context

Two rules pull in different directions. A charger must never be booked twice for the same time,
so the overlap check and the save must happen as one step. But a driver who has paid must get a
confirmed reservation even when the notification service is down. Our evaluation
(`scripts/notification_outage.py`) showed that with a plain HTTP call, or with retries only,
20 of 20 drivers got an error during a notification outage although their card was charged.

## Decision

- **Reservations choose consistency.** `ReservationService.create` checks for overlaps and saves
  inside one lock. If the slot is taken, the request is refused with HTTP 409.
- **Notifications choose availability.** The confirmation message is sent through
  `Outbox(CircuitBreaker(Retry(Http)))`. The HTTP call has a 2-second timeout and is retried up to
  3 times with exponential backoff. After 3 failed messages the circuit opens for 30 seconds and
  calls fail immediately. A message that still fails is kept in the outbox and sent later with
  `POST /v1/outbox/flush`.

## Consequences

- No double bookings, and a notification outage never breaks a payment (20 of 20 confirmed in
  the evaluation).
- A driver may get the confirmation e-mail late. The reservation status in the API is always
  correct, so the e-mail is not the source of truth.
- The outbox lives in memory, so messages waiting in it are lost if the reservation service
  restarts. A database table would fix this (see the limitations in the report).
- The single lock only works for one running copy of the reservation service. Running several
  copies would need the check in the database (a unique constraint or a transaction).
