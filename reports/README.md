# Project report: Software Design and Architecture

Copy this file (and this whole `reports/` folder) into your own project repository at
`<your-repo>/reports/README.md`, and fill it out as your project progresses. Replace each
`--- answer here ---` placeholder with your actual answer: don't rename headings or remove
questions, since this file may be scraped/validated automatically.

For any question asking for a screenshot or diagram, save the image under `reports/figures/` and
reference it as:

```markdown
![description](figures/<image>.png)
```

## Overall project checklist

This checklist is *exhaustive*: nobody is expected to check every box. See the module-tagged
checklist on the [Projects page](../pages/projects.md) for the full list; this is a condensed
version for quick reference while filling out the report.

* [x] Repository scaffolded, SOLID refactor documented, patterns applied (M1-M4, Sprint A)
* [x] Architectural style chosen and justified (M5)
* [x] Domain model and service decomposition documented (M6, M7)
* [x] Resilience patterns applied to at least one call (M8)
* [x] Architecture Decision Records written (M9)
* [x] Quality attribute evaluated and a refactor made in response (M10)
* [x] Report filled out and submitted (Sprint B)

## Group information

### Question 1: Group members

> List the group number and the student/member ID for each team member.

Individual project. Ozan Yalçıntürk, student ID 260504904.

### Question 2: Third-party frameworks

> Did you use any open-source frameworks or libraries not covered in the course? Which ones, and
> how did they help?
>
> _Recommended length: 0-200 words._

FastAPI, httpx and tenacity appear in the course examples (Modules 7 and 8), and I used them in
the same roles: FastAPI for both HTTP services, httpx for the call from the reservation service
to the notification service, and tenacity for retries with exponential backoff.

Libraries the course does not cover:

* **pydantic** checks every request body (for example, a duration must be 15 to 240 minutes in
  steps of 15), so invalid input never reaches the business code and gets HTTP 422.
* **uvicorn** runs the two FastAPI apps.
* **uv** manages the Python version, the dependencies and the lock file.
* **pytest** and **coverage** for the 32 tests (97% line coverage), and **ruff** for linting and
  formatting, also in the GitHub Actions workflow.
* **Graphviz** draws the C4 and state diagrams from text files in `docs/diagrams/`, so the
  diagrams are versioned like code.

I wrote the circuit breaker myself (about 30 lines) instead of using a library, to understand its
three states.

## Structure and design principles (Modules 1-2)

### Question 3: Package structure

> How is your codebase organized into packages/modules? What was the reasoning behind that
> structure?
>
> _Recommended length: 100-200 words._

The repository has two packages under `src/`, one per service: `reservation_service` and
`notification_service`. They never import each other; they only talk over HTTP.

`reservation_service` is split into four layers:

* `domain/`: the business rules (Reservation and its states, TimeSlot, Money, pricing, chargers).
  It imports no framework, so it can be tested with plain Python.
* `application/`: the use cases (`ReservationService`), the events and their observers, and the
  **ports**, the interfaces the use cases need (repositories, payment, notifications).
* `infrastructure/`: concrete classes that implement the ports (in-memory repositories, the
  payment adapter, the HTTP notification clients).
* `api/`: FastAPI routes and pydantic models. It only translates HTTP to use-case calls.

`main.py` is the composition root: the only place that chooses concrete classes and connects
them. Dependencies point inwards (api → application → domain), and infrastructure depends on the
application's interfaces, not the other way round. The notification service is small, so it is
three files (`domain.py`, `store.py`, `main.py`). Tests, scripts, ADRs and diagrams have their
own top-level folders.

### Question 4: SOLID in practice

> Describe one place where you deliberately applied a SOLID principle (or refactored toward one).
> Include a short before/after comparison.
>
> _Recommended length: 150-300 words._

The pay use case. The straightforward first version did four jobs in one method
(full version in `docs/solid-refactor.md`):

```python
def pay(self, reservation_id, card_token):
    r = self.reservations[reservation_id]
    if r["status"] != "PENDING": raise ValueError("cannot pay")
    price = ...                       # if/elif on charger kind and hour
    result = legacy_pay.charge_in_kurus(r["driver_id"], int(price * 100), card_token)
    if not result["ok"]: raise ValueError("declined")
    r["status"] = "CONFIRMED"
    httpx.post("http://localhost:8002/v1/notifications", json={...})
```

It broke three principles. **SRP:** a new price rule, a new payment provider, a new status rule
or a new message would all edit this method. **OCP:** a weekend discount means editing the
if/elif chain. **DIP:** the use case depends on concrete classes (the payment SDK and httpx), so I
could not test it without them.

After the refactor:

```python
def pay(self, reservation_id, card_token):
    reservation = self._reservations.get(reservation_id)
    if not reservation.state.allows("pay"):
        raise InvalidTransitionError(reservation.status, "pay")
    reference = self._payments.charge(reservation.driver_id, reservation.price, card_token)
    reservation.pay(reference)
    return self._save_and_publish(reservation, "reservation.confirmed")
```

Pricing moved to `PricingStrategy` classes, payment to the `PaymentGateway` interface with an
adapter, status rules to the state classes, and the message to an observer of the
`reservation.confirmed` event. `ReservationService` now receives its dependencies in the
constructor as interfaces, so the tests pass in fakes, and a new price rule is a new class that
`main.py` selects with `PRICING=...`.

## Design patterns (Modules 3-4)

### Question 5: Creational or structural patterns

> Which creational or structural patterns did you use, and what problem did each one solve in
> your system? If you considered one and decided against it, say why.
>
> _Recommended length: 150-300 words._

**Factory (creational), `domain/chargers.py`.** Stations have AC chargers (22 kW) and DC chargers
(120 kW) with different prices. `ChargerFactory.create(kind, ...)` returns the right subclass, so
the code that builds stations never names `ACCharger` or `DCCharger`. A new kind is a new
subclass plus `ChargerFactory.register(...)`. This is the simple, registry-based form of a
factory; I did not need the full Factory Method with a creator class hierarchy.

**Adapter (structural), `infrastructure/payment.py`.** The (simulated) payment provider's SDK
wants amounts in kuruş and answers with a dict. Our use cases expect `PaymentGateway.charge(...)`
that takes `Money` and returns a reference or raises `PaymentDeclinedError`. `LegacyPayAdapter`
is the only class that knows both, so changing provider means writing one new adapter.

**Decorator (structural), `infrastructure/notifications.py`.** The HTTP call to the notification
service needed retry, a circuit breaker and an outbox. Each is a class that wraps a
`NotificationClient` and adds one behaviour, and `main.py` stacks them:
`Outbox(CircuitBreaker(Retrying(Http)))`. Each layer is tested alone, and the stack can be
changed without touching the others. I used exactly this to compare three versions in Question 15.

**Considered and rejected:** *Singleton* for the repositories, because it hides a global
dependency and makes tests share state; the composition root creates one instance and passes it
in instead. *Abstract Factory*, because there are no families of objects that must match.
*Builder*, because a reservation has only five fields.

### Question 6: Behavioral patterns

> Which behavioral patterns did you use, and what problem did each one solve?
>
> _Recommended length: 150-300 words._

**State, `domain/states.py`.** A reservation moves PENDING → CONFIRMED → ACTIVE → COMPLETED, and
can be CANCELLED before check-in. Each status is a class that implements only the actions it
allows; any other action raises `InvalidTransitionError` (HTTP 409). There is no if/elif on status
strings anywhere. `allows(action)` lets the service check, before charging a card, that the
reservation can be paid, so a card is never charged twice.

![Reservation states](figures/states.png)

**Strategy, `domain/pricing.py`.** Prices can follow different rules. `FlatPricing` uses the
charger's price per kWh. `TimeOfUsePricing` multiplies it by 1.3 between 17:00 and 22:00 and by
0.8 between 00:00 and 06:00, block by block. The service receives one `PricingStrategy` and only
calls `price()`; `main.py` picks the rule from the `PRICING` setting.

**Observer, `application/events.py`.** After each state change, the service publishes an event
such as `reservation.confirmed`. Two observers subscribe: `NotifyDriver` sends the message and
`AuditLog` records the history (`GET /v1/audit`). The service does not know who listens, so an
invoicing observer could be added without changing it. This also moved the notification call out
of the use case, which made the resilience work in Question 16 possible.

I considered *Command* for check-in and cancel actions, but there is no undo or queue of actions,
so it would only add classes.

## Architectural style (Module 5)

### Question 7: Architectural style

> Which architectural style did you choose (layered, event-driven, microservices, or another)?
> What quality attributes drove that choice, and what did you give up to get them?
>
> _Recommended length: 200-300 words._

The system combines two styles at two levels.

**Between services: two small services in a client-server relationship.** The reservation
service is the client of the notification service over HTTP/JSON (ADR-001). This was driven by
**availability** and **fault isolation**: sending messages depends on outside providers that can
be slow or down, and that must not stop drivers from booking and paying.

**Inside the reservation service: layered architecture with dependency inversion.** The layers
are api, application, domain and infrastructure (Question 3). The application layer defines
interfaces and infrastructure implements them, which is close to a ports-and-adapters
(hexagonal) layout. This was driven by **modifiability** and **testability**: business rules have
no framework or network code, so they are tested with plain Python, and a database, a real
payment provider or a new price rule only changes the outer layer.

Inside the service there is also a small **event-driven** part: use cases publish events, and
observers react (Question 6).

What I gave up:

* **Simplicity.** Two processes to run, and a single feature (paying) now crosses a network.
* **A new failure mode.** The call between the services can fail or be slow, which a single
  service would not have. I had to add a timeout, retries, a circuit breaker and an outbox
  (Question 11), and accept that the confirmation message can arrive late (Question 12).
* **Some indirection.** A layered design with interfaces has more files than one module, which
  is more to read for a small system.

I did not choose a full microservice split (for example separate pricing or payment services):
those parts share one consistency rule with reservations (Question 9).

## Domain-driven design (Module 6)

### Question 8: Domain model

> Describe your domain model. Did you identify more than one bounded context? If yes, what is the
> boundary between them?
>
> _Recommended length: 150-300 words._

**Ubiquitous language:** *driver*, *station*, *charger* (AC or DC), *slot* (a booked period in
15-minute steps), *reservation*, *check-in*, *confirmation*. The same words are used in the code,
the API and this report.

**Entities** have an identity that stays the same while their data changes: `Reservation`,
`Charger` and `Station`. **Value objects** are defined only by their values and are immutable:
`TimeSlot` (start, end; it validates its own length and knows if it overlaps another slot) and
`Money` (amount, currency; never negative, always two decimals).

**Aggregate:** `Reservation` is the aggregate root. Its status changes only through its methods
(`pay`, `check_in`, `complete`, `cancel`), which delegate to the state classes. The rule "no two
active reservations overlap on one charger" spans several reservations, so the application
service enforces it inside one lock when it creates a reservation.

**Two bounded contexts:**

* **Reservation context** (reservation service): stations, chargers, slots, prices, payment.
* **Notification context** (notification service): recipients, channels (email, SMS), messages.

The boundary is the `POST /v1/notifications` contract. The notification context receives only
`recipient`, `subject`, `body`, `channel` and a `reservation_id` as a plain reference. It knows
nothing about chargers or prices, and the word "driver" becomes "recipient" there. In context-map
terms, the notification service is the supplier with a published language (its JSON contract),
and the reservation service is the customer. The payment provider is outside both contexts;
`LegacyPayAdapter` acts as a small anti-corruption layer, so its kuruş amounts and dict replies
never enter our model.

## Microservices (Module 7)

### Question 9: Service decomposition

> Is your system one service or several? If several, how did you decide the boundaries? If one,
> explain why splitting it further would not have helped.
>
> _Recommended length: 150-300 words._

Two services, each with its own process, port and data:

| Service | Owns | Port |
| --- | --- | --- |
| Reservation service | Stations, chargers, reservations, pricing, payment | 8001 |
| Notification service | Messages and delivery channels | 8002 |

I drew the boundary with three questions. **Same bounded context?** Reservations and
notifications use different language and data (Question 8). **Same reason to change?** Price
rules and booking rules change together; message channels and providers change for other
reasons. **Same failure behaviour?** A booking must be correct now; a message can be late. If
the notification provider is down, bookings must continue, which is easiest when notifications
run in another process behind a protected call.

I did not split further. A separate pricing or payment service would sit inside the same
transaction as booking: creating a reservation needs the price, and paying needs the state check
and the charge in one flow. Splitting them would turn one local call into several network calls,
each needing its own timeout and retry, and would make "charge the card exactly once" much harder
to guarantee. For a system of this size, the cost would be higher than the benefit.

### Question 10: API design

> How do your services (or your service and its clients) communicate? Describe the API contract
> for at least one endpoint.
>
> _Recommended length: 100-200 words._

Both services use synchronous REST over HTTP with JSON, versioned in the path (`/v1`). FastAPI
publishes the full contract at `/docs`.

**`POST /v1/reservations`** (reservation service)

```json
{"driver_id": "driver-42", "driver_contact": "ayse@example.com",
 "charger_id": "kadikoy-dc-1", "start": "2026-12-22T18:00:00", "duration_minutes": 60}
```

| Response | When |
| --- | --- |
| `201` with the reservation (`id`, `status: "PENDING"`, `start`, `end`, `price: {"amount": "1872.00", "currency": "TRY"}`) | Created |
| `404` | Unknown charger |
| `409` | The slot overlaps another reservation on this charger |
| `422` | Invalid body, for example a duration that is not a multiple of 15 |

The other actions are `POST /v1/reservations/{id}/pay | check-in | complete | cancel`. An action
the current state does not allow returns `409`, and a declined card returns `402`.

**`POST /v1/notifications`** (notification service, called by the reservation service): body
`recipient, subject, body, reservation_id, channel ("email" or "sms")`, answer `202 Accepted`
with the notification id.

## Distributed systems and resilience (Module 8)

### Question 11: Resilience patterns

> Where did you apply a retry, timeout, or circuit breaker? What failure was it protecting
> against?
>
> _Recommended length: 100-200 words._

All three, on the call from the reservation service to the notification service
(`infrastructure/notifications.py`), stacked as decorators:

1. **Timeout:** every HTTP call has a 2-second timeout, so a slow notification service cannot
   block a payment request forever.
2. **Retry:** a failed call is retried up to 3 times with exponential backoff (0.2 s, then 0.4 s),
   for short failures such as a dropped connection.
3. **Circuit breaker:** after 3 failed messages the circuit opens for 30 seconds and calls fail
   immediately, without waiting on a service that is down. After 30 seconds one trial call is
   allowed (half-open); success closes the circuit.
4. **Fallback (outbox):** if a message still cannot be sent, it is kept and sent later with
   `POST /v1/outbox/flush`, so the payment request never fails because of it.

They protect against the notification service, or its e-mail provider, being down or slow. I
tested this with both services running: after stopping the notification service, the first three
payments took about 0.6 s, the next ones about 1 ms, and all five were confirmed. After a restart
and the 30-second cooldown, the flush delivered all five messages.

### Question 12: Consistency trade-offs

> Did any part of your system have to choose between consistency and availability? How did you
> resolve it?
>
> _Recommended length: 0-200 words. Skip if not applicable._

Yes, and the answer is different for two parts of the system (ADR-002).

**Booking chooses consistency.** Two drivers must never get the same charger at the same time.
The overlap check and the save run inside one lock, and a conflicting request is refused with
HTTP 409 instead of being accepted and fixed later.

**Notifications choose availability.** If the notification service is down, the payment still
succeeds and the confirmation message is sent later from the outbox. The message is eventually
consistent with the reservation: for a while the reservation is CONFIRMED but the driver has no
e-mail yet. This is acceptable because the reservation status in the API is the source of truth.

Limits: the lock only works with one running copy of the reservation service, and the outbox is
in memory. With a database, both would move into it (a constraint or transaction for overlaps, an
outbox table for messages).

## Architecture documentation (Module 9)

### Question 13: Architecture Decision Records

> Include at least one Architecture Decision Record (context, decision, consequences) for a real
> trade-off your group made.

I wrote three ADRs in `docs/adr/`:

* ADR-001: Split the system into a reservation service and a notification service.
* ADR-002: Bookings are strongly consistent, notifications are eventually consistent (below).
* ADR-003: Keep data in memory, behind repository interfaces.

**ADR-002: Bookings are strongly consistent, notifications are eventually consistent**

*Status:* Accepted

*Context:* Two rules pull in different directions. A charger must never be booked twice for the
same time, so the overlap check and the save must happen as one step. But a driver who has paid
must get a confirmed reservation even when the notification service is down. My evaluation
(`scripts/notification_outage.py`) showed that with a plain HTTP call, or with retries only, 20 of
20 drivers got an error during a notification outage although their card was charged.

*Decision:* Reservations choose consistency: `ReservationService.create` checks for overlaps and
saves inside one lock, and refuses a conflict with HTTP 409. Notifications choose availability:
the message goes through `Outbox(CircuitBreaker(Retry(Http)))` with a 2-second timeout, 3
attempts with exponential backoff, a circuit that opens for 30 seconds after 3 failures, and an
outbox that keeps failed messages for `POST /v1/outbox/flush`.

*Consequences:* No double bookings, and a notification outage never breaks a payment. A driver may
get the confirmation late, but the API status is always correct. Messages in the in-memory outbox
are lost on a restart, and the single lock only works for one copy of the service; both would need
a database to remove.

### Question 14: Architecture diagram

> Include a C4-style (or equivalent) diagram of your overall system architecture and explain the
> steps in it.
>
> _Recommended length: 200-400 words + diagram._

**Level 1, system context.** A driver uses ChargeSlot to book and pay for a charging slot.
ChargeSlot uses two outside systems, both simulated in this project: a payment provider and an
e-mail/SMS provider.

![C4 system context](figures/context.png)

**Level 2, containers.** ChargeSlot is two FastAPI services, each with its own in-memory store.
The orange arrow is the only call between them, and the one protected by the resilience patterns.

![C4 container diagram](figures/containers.png)

**Level 3, components of the reservation service.** Arrows show dependencies. The dashed arrows
show infrastructure classes implementing the interfaces (ports) defined in the application layer.

![Components of the reservation service](figures/components.png)

**The steps of one booking:**

1. The driver calls `GET /v1/stations` and picks a charger.
2. `POST /v1/reservations`: the route validates the body with pydantic and calls
   `ReservationService.create`. The service builds a `TimeSlot`, checks for overlaps inside the
   lock, prices the slot with the configured `PricingStrategy`, saves the reservation as PENDING
   and publishes `reservation.created` (recorded by the audit log).
3. `POST /v1/reservations/{id}/pay`: the service checks that the state allows paying, charges the
   card through `PaymentGateway` (the adapter converts lira to kuruş), moves the reservation to
   CONFIRMED and publishes `reservation.confirmed`.
4. The `NotifyDriver` observer builds the message and sends it through the decorator stack to
   `POST /v1/notifications`. If the notification service is down, the message waits in the
   outbox, and the driver still gets the confirmed reservation in the response.
5. Later the driver checks in (ACTIVE) and completes the session (COMPLETED), or cancels before
   check-in (CANCELLED), which frees the slot.

## Quality evaluation and refactoring (Module 10)

### Question 15: Quality attribute scenario

> State one quality attribute scenario you evaluated your design against (for example: "the
> system should handle a 10x traffic spike without manual intervention"). What did the evaluation
> find?
>
> _Recommended length: 150-300 words._

**Availability during a notification outage:**

| Part | Value |
| --- | --- |
| Stimulus | A driver pays for a reservation |
| Environment | The notification service is down; normal load |
| Response | The reservation is confirmed; the message is delivered when the service is back |
| Response measure | 100% of payments return CONFIRMED, each in under 1 s, and 100% of the missed messages are delivered after recovery |

The call from payment to notification is a **trade-off point**: making it synchronous keeps the
flow simple, but it lets a notification failure reach the payment request.

To evaluate it, `scripts/notification_outage.py` creates and pays 20 reservations while the
notification service is unreachable, with three versions of the notification call:

| Version | Confirmed | Errors | Cards charged | Median time | Messages kept |
| --- | --- | --- | --- | --- | --- |
| 1. Plain HTTP call | 0 / 20 | 20 | 20 | 3 ms | 0 |
| 2. Retry only | 0 / 20 | 20 | 20 | 605 ms | 0 |
| 3. Final design | 20 / 20 | 0 | 20 | 3 ms | 20 |

The evaluation found a serious problem in versions 1 and 2: every driver got an error (HTTP 500)
**although the card had been charged** and the reservation was saved as CONFIRMED. Retry alone
did not help; it only made each failure 0.6 s slower. Neither version met the scenario. The
final design meets it: 20 of 20 confirmed, the slowest payment took 0.6 s (the first three, before
the circuit opened), and all 20 messages were kept for later. The test
`tests/test_quality_scenario.py` checks the same scenario on every run, including that the flush
delivers every kept message.

### Question 16: Refactor driven by the evaluation

> Describe a refactor you made as a direct result of that evaluation.
>
> _Recommended length: 100-200 words._

The evaluation showed that the notification call must never decide whether a payment succeeds.
I changed three things:

1. **The notification left the use case.** `pay()` no longer calls the notification client; it
   saves the new state and publishes `reservation.confirmed`, and the `NotifyDriver` observer
   sends the message (Observer, Question 6).
2. **A circuit breaker was added as a decorator** around the retrying client. After 3 failures it
   stops calling the dead service for 30 seconds, so later payments do not wait 0.6 s each.
3. **An outbox was added as the outermost decorator.** If delivery still fails, it keeps the
   message instead of raising, and `POST /v1/outbox/flush` sends the waiting messages.

Because these are decorators over the same `NotificationClient` interface, the use case and the
HTTP client did not change; only the stack in `main.py` did. Result: 0 of 20 confirmed before,
20 of 20 after.

## Overall discussion

### Question 17: Struggles

> What were the biggest struggles in the project, and how did you address them?
>
> _Recommended length: 200-400 words._

**Time.** I joined the program through DGS and started the course in week 10, so I had about one
week for a project that other students built over two months. I addressed this by keeping the
scope small on purpose: in-memory storage, a simulated payment provider and simulated e-mail. I
recorded each of these choices (ADR-003) so they are limits I can explain, not gaps. The course
says a small system with a clearly justified architecture beats a large one without, and I
followed that.

**Using patterns for real reasons.** With a checklist that asks for patterns, it is easy to add
them where they do not belong. For each pattern I first wrote down the problem in this domain
(for example: "a reservation in a given status allows only some actions"), and only then chose
the pattern. I also wrote down the patterns I rejected and why (Questions 5 and 6).

**Charging a card twice.** In the first design, `pay()` charged the card and then asked the
reservation to change state. Paying a reservation twice would have charged the card twice before
the state class refused it. I added `allows(action)` to the state classes so the service checks
first, and the test `test_paying_twice_does_not_charge_the_card_twice` keeps it that way.

**Testing failures without slow or random tests.** Resilience code is hard to test with real
outages. I used httpx's `MockTransport` to simulate connection errors, very short retry waits in
tests, and a clock passed into the circuit breaker, so the tests can "move time forward" past
the 30-second cooldown instantly. All 32 tests run in about 2 seconds.

**Understanding the evaluation result.** At first I expected retries to fix the outage problem.
Measuring the three versions showed they did not, and that drivers were charged and still saw an
error. That changed my view of the problem from "make the call more reliable" to "make the
payment independent of the call".

### Question 18: Contributions and AI tool usage

> State each team member's individual contributions. Additionally, state if/how you used
> generative AI tools (ChatGPT, Copilot, etc.) in the project.
>
> _Recommended length: 50-300 words._

This is an individual project, so all the work is mine: choosing the domain and scope, the design
decisions, running and checking everything, and the presentation.

I used Claude (Anthropic) as an AI assistant throughout the project. It generated the code, the
tests, the diagrams and a first draft of this report and the ADRs from the design decisions we
discussed. I reviewed the code, ran the tests and the outage evaluation myself, tried the services
over HTTP, and checked the numbers in this report against my own results. The course FAQ allows
AI tools as aids, as long as their output is validated and the work is understood, and I can
explain every part of the design.

### Question 19: Extras

> Did you implement anything not covered by the questions above? What, and why?
>
> _Recommended length: 0-200 words._

* **Evaluation script** (`scripts/notification_outage.py`): reproduces the Question 15 table with
  one command, so the result can be checked by anyone.
* **Quality scenario as a test** (`tests/test_quality_scenario.py`): the scenario is checked on
  every test run, not only once.
* **GitHub Actions workflow**: runs ruff and the tests on every push and pull request.
* **Audit log** (`GET /v1/audit`): a second observer, showing that new listeners need no change
  in the use cases.
* **Design brief and run instructions** in the repository's `README.md`, and diagrams kept as
  Graphviz source files in `docs/diagrams/`.
* **97% line coverage** with 32 tests.
