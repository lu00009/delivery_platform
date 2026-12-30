"""The merchant or courier a payout is for: finding, locking and naming them."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.phone import mask_phone
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.ledger import service as ledger
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants import service as merchants_service
from app.modules.merchants.errors import MerchantNotFound
from app.modules.payouts import repository
from app.modules.payouts.models import PayoutPartyType
from app.modules.payouts.repository import PartyInfo
from app.modules.users.models import User


def account_of(party_type: PayoutPartyType, party_id: uuid.UUID) -> str:
    """The party's ledger account."""
    match party_type:
        case PayoutPartyType.MERCHANT:
            return ledger.merchant_account(party_id)
        case PayoutPartyType.COURIER:
            return ledger.courier_account(party_id)


def user_label(user: User | None) -> str | None:
    if user is None:
        return None
    return user.full_name or user.email or (mask_phone(user.phone) if user.phone else None)


async def _found(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID, *, lock: bool
) -> PartyInfo:
    party = await repository.get_party(session, party_type, party_id, lock=lock)
    if party is not None:
        return party
    if party_type == PayoutPartyType.MERCHANT:
        raise MerchantNotFound(details={"merchant_id": str(party_id)})
    raise CourierNotFound(details={"courier_id": str(party_id)})


async def get(session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID) -> PartyInfo:
    return await _found(session, party_type, party_id, lock=False)


async def lock(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> PartyInfo:
    """Lock the party for everything that moves its payout money, until the transaction ends.

    The lock on the ledger account comes first, as in older releases that
    knew only that one, then the party's row, so its status, name and
    settings stay as read.
    """
    await ledger.lock_account(session, account_of(party_type, party_id))
    return await _found(session, party_type, party_id, lock=True)


async def of_courier(session: AsyncSession, user: User) -> PartyInfo:
    """The calling courier. 404 ``COURIER_NOT_FOUND`` without a profile."""
    courier = await couriers_repository.get_by_user(session, user.id)
    if courier is None:
        raise CourierNotFound()
    return await get(session, PayoutPartyType.COURIER, courier.id)


async def of_owner(session: AsyncSession, user: User, merchant_id: uuid.UUID | None) -> PartyInfo:
    """The merchant ``user`` owns: ``merchant_id``, or their only one when it is omitted."""
    if merchant_id is None:
        merchant_id = (await merchants_service.resolve_staff_merchant(session, user, None)).id
    if await merchants_repository.get_for_owner(session, user.id, merchant_id) is None:
        raise MerchantNotFound()
    return await get(session, PayoutPartyType.MERCHANT, merchant_id)
