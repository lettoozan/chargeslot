"""Adapter pattern for payments.

FakeLegacyPayClient stands in for a third-party payment SDK we cannot change: it wants amounts in
kuruş (1/100 lira) and answers with a dict. Our code expects the PaymentGateway interface
(Money in, payment reference out, PaymentDeclinedError on failure). LegacyPayAdapter is the only
class that knows both sides.
"""

from decimal import Decimal
from uuid import uuid4

from reservation_service.application.ports import PaymentGateway
from reservation_service.domain.errors import PaymentDeclinedError
from reservation_service.domain.values import Money


class FakeLegacyPayClient:
    """Simulated provider. The token "tok_declined" is always refused (for demos and tests)."""

    def __init__(self) -> None:
        self.charges: list[dict] = []

    def charge_in_kurus(self, customer: str, amount_kurus: int, token: str) -> dict:
        if token == "tok_declined":
            return {"ok": False, "error_code": "CARD_DECLINED"}
        result = {"ok": True, "txn": f"lp_{uuid4().hex[:10]}", "kurus": amount_kurus}
        self.charges.append({"customer": customer, **result})
        return result


class LegacyPayAdapter(PaymentGateway):
    def __init__(self, client: FakeLegacyPayClient) -> None:
        self._client = client

    def charge(self, customer_id: str, amount: Money, card_token: str) -> str:
        kurus = int((amount.amount * Decimal(100)).to_integral_value())
        result = self._client.charge_in_kurus(customer_id, kurus, card_token)
        if not result["ok"]:
            raise PaymentDeclinedError(f"Payment declined: {result['error_code']}.")
        return result["txn"]
