import uuid
from collections.abc import Iterable

from sqlalchemy import String, cast, func, literal, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import Courier
from app.modules.ledger.models import LedgerEntry
from app.modules.merchants.models import Merchant
from app.modules.payouts.models import (
    CourierBonus,
    Payout,
    PayoutAccount,
    PayoutPartyType,
    PayoutStatus,
)
from app.modules.users.models import User


async def add(session: AsyncSession, payout: Payout) -> Payout:
    session.add(payout)
    await session.flush()
    return payout


async def save(session: AsyncSession) -> None:
    await session.flush()


async def get(session: AsyncSession, payout_id: uuid.UUID) -> Payout | None:
    payout: Payout | None = await session.get(Payout, payout_id)
    return payout


async def lock(session: AsyncSession, payout_id: uuid.UUID) -> Payout | None:
    payout: Payout | None = await session.scalar(
        select(Payout)
        .where(Payout.id == payout_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return payout


async def requested_total(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> int:
    """The amount of the party's payouts still ``requested``: reserved, not yet paid."""
    total = await session.scalar(
        select(func.coalesce(func.sum(Payout.amount_santim), 0)).where(
            Payout.party_type == party_type,
            Payout.party_id == party_id,
            Payout.status == PayoutStatus.REQUESTED,
        )
    )
    return int(total or 0)


async def list_payouts(
    session: AsyncSession,
    *,
    status: PayoutStatus | None,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[Payout]:
    statement = select(Payout)
    if status is not None:
        statement = statement.where(Payout.status == status)
    if party_type is not None:
        statement = statement.where(Payout.party_type == party_type)
    if party_id is not None:
        statement = statement.where(Payout.party_id == party_id)
    result = await session.scalars(
        statement.order_by(Payout.created_at.desc(), Payout.id.desc()).limit(limit).offset(offset)
    )
    return list(result)


async def party_names(
    session: AsyncSession, payouts: list[Payout]
) -> dict[tuple[PayoutPartyType, uuid.UUID], str]:
    merchant_ids = {p.party_id for p in payouts if p.party_type == PayoutPartyType.MERCHANT}
    courier_ids = {p.party_id for p in payouts if p.party_type == PayoutPartyType.COURIER}
    names: dict[tuple[PayoutPartyType, uuid.UUID], str] = {}
    if merchant_ids:
        for merchant_id, name in await session.execute(
            select(Merchant.id, Merchant.name).where(Merchant.id.in_(merchant_ids))
        ):
            names[(PayoutPartyType.MERCHANT, merchant_id)] = name
    if courier_ids:
        for courier_id, name in await session.execute(
            select(Courier.id, Courier.full_name).where(Courier.id.in_(courier_ids))
        ):
            names[(PayoutPartyType.COURIER, courier_id)] = name
    return names


async def party_balances(
    session: AsyncSession,
    party_type: PayoutPartyType,
    *,
    q: str | None,
    nonzero_only: bool,
    limit: int,
    offset: int,
) -> list[tuple[uuid.UUID, str, int, int]]:
    """(id, name, ledger balance, requested payouts) per merchant or courier, largest balance first.

    The account is ``<party_type>:<id>`` (``ledger.service.merchant_account``).
    """
    party = Merchant if party_type == PayoutPartyType.MERCHANT else Courier
    name = Merchant.name if party_type == PayoutPartyType.MERCHANT else Courier.full_name
    account = literal(f"{party_type.value}:") + cast(party.id, String)
    balance = (
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0))
        .where(LedgerEntry.account == account)
        .correlate(party)
        .scalar_subquery()
    )
    requested = (
        select(func.coalesce(func.sum(Payout.amount_santim), 0))
        .where(
            Payout.party_type == party_type,
            Payout.party_id == party.id,
            Payout.status == PayoutStatus.REQUESTED,
        )
        .correlate(party)
        .scalar_subquery()
    )
    statement = select(party.id, name, balance.label("balance"), requested.label("requested"))
    if q:
        statement = statement.where(name.icontains(q.strip(), autoescape=True))
    if nonzero_only:
        statement = statement.where(or_(balance != 0, requested != 0))
    result = await session.execute(
        statement.order_by(balance.desc(), party.id).limit(limit).offset(offset)
    )
    return [(pid, pname, int(b), int(r)) for pid, pname, b, r in result]


async def add_bonus(session: AsyncSession, bonus: CourierBonus) -> CourierBonus:
    session.add(bonus)
    await session.flush()
    return bonus


async def list_bonuses(
    session: AsyncSession, courier_id: uuid.UUID, *, limit: int, offset: int
) -> list[tuple[CourierBonus, User]]:
    """The courier's bonuses with the admin who gave each, newest first."""
    result = await session.execute(
        select(CourierBonus, User)
        .join(User, User.id == CourierBonus.granted_by_admin_id)
        .where(CourierBonus.courier_id == courier_id)
        .order_by(CourierBonus.created_at.desc(), CourierBonus.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(bonus, admin) for bonus, admin in result.all()]


# ---------------------------------------------------------------------------
# Payout accounts

Party = tuple[PayoutPartyType, uuid.UUID]


async def get_account(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> PayoutAccount | None:
    account: PayoutAccount | None = await session.scalar(
        select(PayoutAccount).where(
            PayoutAccount.party_type == party_type, PayoutAccount.party_id == party_id
        )
    )
    return account


async def accounts_for(
    session: AsyncSession, parties: Iterable[Party]
) -> dict[Party, PayoutAccount]:
    """The payout account of each party that has one."""
    keys = set(parties)
    if not keys:
        return {}
    result = await session.scalars(
        select(PayoutAccount).where(
            tuple_(PayoutAccount.party_type, PayoutAccount.party_id).in_(keys)
        )
    )
    return {(a.party_type, a.party_id): a for a in result}


async def put_account(
    session: AsyncSession,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    values: dict[str, object],
) -> PayoutAccount:
    """Insert the party's account or replace its fields, in one statement.

    ``ON CONFLICT DO UPDATE``: two concurrent saves cannot both insert; the
    later one wins.
    """
    statement = (
        insert(PayoutAccount)
        .values(party_type=party_type, party_id=party_id, **values)
        .on_conflict_do_update(
            index_elements=[PayoutAccount.party_type, PayoutAccount.party_id],
            set_={**values, "updated_at": func.now()},
        )
        .returning(PayoutAccount)
        .execution_options(populate_existing=True)
    )
    account: PayoutAccount = (await session.scalars(statement)).one()
    return account
