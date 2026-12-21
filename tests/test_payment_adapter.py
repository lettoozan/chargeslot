from decimal import Decimal

import pytest

from reservation_service.domain.errors import PaymentDeclinedError
from reservation_service.domain.values import Money
from reservation_service.infrastructure.payment import FakeLegacyPayClient, LegacyPayAdapter


def test_adapter_converts_lira_to_kurus_and_returns_reference():
    legacy = FakeLegacyPayClient()
    reference = LegacyPayAdapter(legacy).charge("d1", Money(Decimal("228.80")), "tok_visa")
    assert reference.startswith("lp_")
    assert legacy.charges[0]["kurus"] == 22880


def test_adapter_turns_a_declined_answer_into_a_domain_error():
    with pytest.raises(PaymentDeclinedError):
        LegacyPayAdapter(FakeLegacyPayClient()).charge("d1", Money(Decimal("5")), "tok_declined")
