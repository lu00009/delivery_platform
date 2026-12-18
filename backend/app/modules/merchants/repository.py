import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.merchants.models import (
    Merchant,
    MerchantDocument,
    MerchantDocumentStatus,
    MerchantHours,
    MerchantStaff,
    MerchantStaffRole,
    MerchantStatus,
)
from app.modules.users.models import User


async def add(session: AsyncSession, merchant: Merchant) -> Merchant:
    session.add(merchant)
    await session.flush()
    await session.refresh(merchant)  # loads the computed latitude / longitude
    return merchant


async def save(session: AsyncSession, merchant: Merchant) -> Merchant:
    await session.flush()
    await session.refresh(merchant)
    return merchant


async def get(
    session: AsyncSession, merchant_id: uuid.UUID, *, for_update: bool = False
) -> Merchant | None:
    statement = select(Merchant).where(Merchant.id == merchant_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def get_for_owner(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    merchant_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Merchant | None:
    """The merchant only if ``owner_user_id`` owns it."""
    statement = select(Merchant).where(
        Merchant.id == merchant_id, Merchant.owner_user_id == owner_user_id
    )
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def get_for_member(
    session: AsyncSession, user_id: uuid.UUID, merchant_id: uuid.UUID, *, for_update: bool = False
) -> Merchant | None:
    """The merchant only if ``user_id`` is on its staff (owner or staff)."""
    statement = (
        select(Merchant)
        .join(MerchantStaff, MerchantStaff.merchant_id == Merchant.id)
        .where(Merchant.id == merchant_id, MerchantStaff.user_id == user_id)
    )
    if for_update:
        statement = statement.with_for_update(of=Merchant).execution_options(populate_existing=True)
    return await session.scalar(statement)


async def merchant_ids_for_member(session: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """The merchants ``user_id`` is on the staff of, oldest membership first."""
    result = await session.scalars(
        select(MerchantStaff.merchant_id)
        .where(MerchantStaff.user_id == user_id)
        .order_by(MerchantStaff.created_at, MerchantStaff.id)
    )
    return list(result)


async def slug_exists(session: AsyncSession, slug: str) -> bool:
    found = await session.scalar(select(Merchant.id).where(Merchant.slug == slug))
    return found is not None


async def list_all(
    session: AsyncSession, *, status: MerchantStatus | None, limit: int, offset: int
) -> list[Merchant]:
    statement = select(Merchant).order_by(Merchant.updated_at, Merchant.id)
    if status is not None:
        statement = statement.where(Merchant.status == status)
    return list(await session.scalars(statement.limit(limit).offset(offset)))


async def add_staff(session: AsyncSession, staff: MerchantStaff) -> None:
    session.add(staff)
    await session.flush()


async def list_hours(session: AsyncSession, merchant_id: uuid.UUID) -> list[MerchantHours]:
    result = await session.scalars(
        select(MerchantHours)
        .where(MerchantHours.merchant_id == merchant_id)
        .order_by(MerchantHours.weekday)
    )
    return list(result)


async def replace_hours(
    session: AsyncSession, merchant_id: uuid.UUID, hours: Sequence[MerchantHours]
) -> None:
    await session.execute(delete(MerchantHours).where(MerchantHours.merchant_id == merchant_id))
    session.add_all(hours)
    await session.flush()


async def list_documents(session: AsyncSession, merchant_id: uuid.UUID) -> list[MerchantDocument]:
    result = await session.scalars(
        select(MerchantDocument)
        .where(MerchantDocument.merchant_id == merchant_id)
        .order_by(MerchantDocument.created_at, MerchantDocument.id)
    )
    return list(result)


async def document_key_exists(session: AsyncSession, object_key: str) -> bool:
    found = await session.scalar(
        select(MerchantDocument.id).where(MerchantDocument.object_key == object_key)
    )
    return found is not None


async def add_document(session: AsyncSession, document: MerchantDocument) -> MerchantDocument:
    session.add(document)
    await session.flush()
    return document


async def verify_pending_documents(session: AsyncSession, merchant_id: uuid.UUID) -> None:
    await session.execute(
        update(MerchantDocument)
        .where(
            MerchantDocument.merchant_id == merchant_id,
            MerchantDocument.status == MerchantDocumentStatus.PENDING,
        )
        .values(status=MerchantDocumentStatus.VERIFIED)
        .execution_options(synchronize_session="fetch")
    )


async def list_staff(
    session: AsyncSession, merchant_id: uuid.UUID
) -> list[tuple[MerchantStaff, User]]:
    """Members with their users: the owner first, then by when they joined."""
    result = await session.execute(
        select(MerchantStaff, User)
        .join(User, User.id == MerchantStaff.user_id)
        .where(MerchantStaff.merchant_id == merchant_id)
        .order_by(
            (MerchantStaff.role != MerchantStaffRole.OWNER),
            MerchantStaff.created_at,
            MerchantStaff.id,
        )
    )
    return [(staff, user) for staff, user in result.all()]


async def get_staff(
    session: AsyncSession, merchant_id: uuid.UUID, staff_id: uuid.UUID
) -> MerchantStaff | None:
    return await session.scalar(
        select(MerchantStaff).where(
            MerchantStaff.id == staff_id, MerchantStaff.merchant_id == merchant_id
        )
    )


async def count_staff(session: AsyncSession, merchant_id: uuid.UUID) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(MerchantStaff)
        .where(
            MerchantStaff.merchant_id == merchant_id, MerchantStaff.role == MerchantStaffRole.STAFF
        )
    )
    return count or 0


async def remove_staff(session: AsyncSession, staff: MerchantStaff) -> None:
    await session.delete(staff)
    await session.flush()
