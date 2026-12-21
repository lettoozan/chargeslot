# ADR-003: Keep data in memory, behind repository interfaces

## Status

Accepted

## Context

The project is about design and architecture, and it had one week. A real database would add
setup, migrations and a container, but would not show any new design idea. At the same time we
do not want the business code to depend on where data is stored.

## Decision

Define `ReservationRepository` and `StationRepository` as interfaces (ports) in the application
layer, and implement them with in-memory classes in the infrastructure layer. The use cases only
see the interfaces; `main.py` chooses the in-memory classes.

## Consequences

- The services start instantly and the tests need no database.
- All data is lost when a service restarts, so this is not ready for production.
- Moving to PostgreSQL means writing two new repository classes and changing one line in
  `main.py`; no use case or domain class changes. This is the Dependency Inversion Principle in
  practice.
