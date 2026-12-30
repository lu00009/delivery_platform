"""Payees with money and a payout account, for the payout tests."""

import uuid
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger.models import PLATFORM_ACCOUNT, LedgerEntry, LedgerEntryType
from app.modules.payouts.models import PayoutAccount, PayoutMethod, PayoutPartyType
from tests.modules.ledger.helpers import Prices
from tests.modules.orders.helpers import Parties

API = "/api/v1"
COURIER_PAYOUTS_URL = f"{API}/courier/payouts"
MERCHANT_PAYOUTS_URL = f"{API}/merchant/payouts"
COURIER_ACCOUNT_URL = f"{API}/couriers/me/payout-account"

PRICES = Prices(subtotal=60_000, commission=6_000, courier_earning=20_000)
MERCHANT_NET = 54_000
COURIER_NET = 20_000

COURIER_NAME = "Chaltu Tadesse"
MERCHANT_NAME = "Adama Burger House"


def account_row(
    party_type: PayoutPartyType, party_id: uuid.UUID, holder: str, **fields: Any
) -> PayoutAccount:
    return PayoutAccount(
        party_type=party_type,
        party_id=party_id,
        account_holder_name=holder,
        **{
            "method": PayoutMethod.TELEBIRR,
            "telebirr_phone": "+251911223344",
            **fields,
        },
    )


async def add_accounts(session: AsyncSession, parties: Parties) -> None:
    """A verified payout account for the merchant and the courier, entered long ago."""
    session.add_all(
        [
            account_row(
                PayoutPartyType.MERCHANT,
                parties.merchant.id,
                MERCHANT_NAME,
                method=PayoutMethod.BANK_TRANSFER,
                telebirr_phone=None,
                bank_name="Awash Bank",
                account_number="1000123456789",
            ),
            account_row(PayoutPartyType.COURIER, parties.courier.id, COURIER_NAME),
        ]
    )
    await session.flush()


async def take_back(session: AsyncSession, account: str, amount: int) -> None:
    """Reverse money the party had earned, as a refund does."""
    event_key = f"test_take_back:{uuid.uuid4()}"
    session.add_all(
        LedgerEntry(
            event_key=event_key,
            account=name,
            entry_type=LedgerEntryType.ADJUSTMENT,
            amount_santim=santim,
        )
        for name, santim in ((account, -amount), (PLATFORM_ACCOUNT, amount))
    )
    await session.flush()


def idem(headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    return {**headers, "Idempotency-Key": key or uuid.uuid4().hex}


async def withdraw(
    client: AsyncClient,
    url: str,
    headers: dict[str, str],
    amount: int,
    *,
    key: str | None = None,
) -> Response:
    return await client.post(
        f"{url}/withdraw", json={"amount_santim": amount}, headers=idem(headers, key)
    )
