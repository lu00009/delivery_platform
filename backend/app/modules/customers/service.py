"""Customers for admins: search, detail with order totals, suspend and reactivate.

Suspending sets the user ``suspended`` and revokes every refresh token; the
next authenticated call with an access token already issued gets 403
``ACCOUNT_SUSPENDED``. Orders already placed carry on. Both changes lock the
user row and are audited (entity ``customer``).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.auth import repository as auth_repository
from app.modules.customers import repository
from app.modules.customers.errors import CustomerNotFound, InvalidCustomerStatus
from app.modules.customers.repository import CustomerSort
from app.modules.customers.schemas import CustomerDetailOut, CustomerSummaryOut
from app.modules.users.models import User, UserStatus

AUDIT_ENTITY_TYPE = "customer"


def _summary_fields(user: User, order_count: int) -> dict[str, Any]:
    return {
        "id": user.id,
        "phone": user.phone,
        "full_name": user.full_name,
        "email": user.email,
        "status": user.status,
        "order_count": order_count,
        "last_login_at": user.last_login_at,
        "created_at": user.created_at,
    }


async def list_customers(
    session: AsyncSession,
    *,
    q: str | None,
    status: UserStatus | None,
    sort: CustomerSort,
    page: PageParams,
) -> Page[CustomerSummaryOut]:
    rows = await repository.list_customers(
        session, q=q, status=status, sort=sort, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([CustomerSummaryOut(**_summary_fields(u, n)) for u, n in rows])


async def _detail_out(session: AsyncSession, user: User) -> CustomerDetailOut:
    stats = await repository.order_stats(session, user.id)
    return CustomerDetailOut(
        **_summary_fields(user, stats.total),
        preferred_language=user.preferred_language,
        phone_verified=user.phone_verified,
        delivered_count=stats.delivered,
        cancelled_count=stats.cancelled,
        spent_santim=stats.spent_santim,
        last_order_at=stats.last_order_at,
        updated_at=user.updated_at,
    )


async def get_customer(session: AsyncSession, customer_id: uuid.UUID) -> CustomerDetailOut:
    user = await repository.get_customer(session, customer_id)
    if user is None:
        raise CustomerNotFound()
    return await _detail_out(session, user)


async def set_suspended(
    session: AsyncSession,
    actor: AdminActor,
    customer_id: uuid.UUID,
    *,
    suspended: bool,
    reason: str | None,
    now: datetime,
) -> CustomerDetailOut:
    """active -> suspended (sessions revoked), or suspended -> active. 409 otherwise."""
    user = await repository.get_customer(session, customer_id, for_update=True)
    if user is None:
        raise CustomerNotFound()
    expected = UserStatus.ACTIVE if suspended else UserStatus.SUSPENDED
    if user.status is not expected:
        raise InvalidCustomerStatus()
    before = {"status": user.status.value}
    user.status = UserStatus.SUSPENDED if suspended else UserStatus.ACTIVE
    await session.flush()
    if suspended:
        await auth_repository.revoke_all_for_user(session, user.id, now)
    after: dict[str, Any] = {"status": user.status.value}
    if reason is not None:
        after["reason"] = reason
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.{'suspend' if suspended else 'reactivate'}",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=user.id,
        before=before,
        after=after,
    )
    return await _detail_out(session, user)
