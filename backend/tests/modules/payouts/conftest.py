from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.sms import InMemorySmsAdapter, get_sms_adapter
from app.modules.payments.providers import FakeProvider
from tests.modules.ledger.conftest import parties, provider
from tests.modules.ledger.helpers import deliver, insert_priced_order, pay
from tests.modules.orders.helpers import Parties
from tests.modules.payouts.helpers import PRICES

__all__ = ["parties", "provider"]


@pytest.fixture
async def earned(db_session: AsyncSession, parties: Parties, provider: FakeProvider) -> None:
    """One order delivered now: the merchant is owed MERCHANT_NET, the courier COURIER_NET."""
    order = await insert_priced_order(
        db_session, parties.customer, parties.merchant, PRICES, courier=parties.courier
    )
    await pay(db_session, provider, order.checkout_group_id)
    await deliver(db_session, parties.owner, parties.courier_user, order.id)


@pytest.fixture
def use_settings(app: FastAPI, settings: Settings) -> Callable[..., None]:
    def apply(**changes: Any) -> None:
        changed = settings.model_copy(update=changes)
        app.dependency_overrides[get_settings] = lambda: changed

    return apply


@pytest.fixture
def settled(use_settings: Callable[..., None]) -> None:
    """No settlement hold: what was earned is available at once."""
    use_settings(settlement_hold_days=0)


@pytest.fixture
def sms(app: FastAPI) -> InMemorySmsAdapter:
    adapter = InMemorySmsAdapter()
    app.dependency_overrides[get_sms_adapter] = lambda: adapter
    return adapter
