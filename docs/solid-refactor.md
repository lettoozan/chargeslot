# SOLID refactor: the pay use case

## Before: one method with four reasons to change

The straightforward first version of `pay()` did everything itself:

```python
class ReservationService:
    def pay(self, reservation_id: str, card_token: str) -> dict:
        r = self.reservations[reservation_id]
        if r["status"] != "PENDING":
            raise ValueError("cannot pay")
        charger = self.find_charger(r["charger_id"])
        # 1. pricing rules
        price = 0
        for block in r["blocks"]:
            rate = 15 if charger["kind"] == "DC" else 10
            if 17 <= block.hour < 22:
                rate *= 1.3
            elif block.hour < 6:
                rate *= 0.8
            price += rate * charger["kwh_per_block"]
        # 2. the payment SDK, called directly, in kuruş
        result = legacy_pay.charge_in_kurus(r["driver_id"], int(price * 100), card_token)
        if not result["ok"]:
            raise ValueError("declined")
        # 3. state rules as strings
        r["status"] = "CONFIRMED"
        # 4. the other service, called directly
        httpx.post("http://localhost:8002/v1/notifications", json={"to": r["contact"]})
        return r
```

Problems:

- **SRP:** a new price rule, a new payment provider, a new message and a new status rule all
  edit this one method.
- **OCP:** adding a weekend discount means editing the if/elif chain.
- **DIP:** the use case depends on concrete classes (`legacy_pay`, `httpx`), so it cannot be
  tested without them.

## After: each job has its own class, behind an interface

```python
def pay(self, reservation_id: str, card_token: str) -> Reservation:
    reservation = self._reservations.get(reservation_id)
    if not reservation.state.allows("pay"):
        raise InvalidTransitionError(reservation.status, "pay")
    reference = self._payments.charge(reservation.driver_id, reservation.price, card_token)
    reservation.pay(reference)
    return self._save_and_publish(reservation, "reservation.confirmed")
```

| Job | Before | After |
| --- | --- | --- |
| Pricing | if/elif inside `pay()` | `PricingStrategy` (`FlatPricing`, `TimeOfUsePricing`), price set when the reservation is created |
| Payment | SDK called directly, kuruş maths in the use case | `PaymentGateway` interface, `LegacyPayAdapter` |
| Status rules | strings compared in the use case | `Reservation` + state classes |
| Notification | `httpx.post` inside `pay()` | `reservation.confirmed` event, `NotifyDriver` observer |

The result: `pay()` is 6 lines, the tests replace payment and notifications with fakes, and a new
price rule is a new class that `main.py` selects with `PRICING=...`.
