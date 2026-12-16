import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import CustomersManage, CustomersView
from app.modules.browse.router import NowDep
from app.modules.customers import service
from app.modules.customers.repository import CustomerSort
from app.modules.customers.schemas import (
    CustomerDetailOut,
    CustomerSummaryOut,
    CustomerSuspendIn,
)
from app.modules.users.models import UserStatus

admin_router = APIRouter(prefix="/admin/customers", tags=["admin: customers"])


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.get("", response_model=Page[CustomerSummaryOut], responses=_errors(401, 403, 422))
async def list_customers(
    _: CustomersView,
    session: SessionDep,
    page: PageParamsDep,
    q: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=100,
            description="Part of the name or email, or phone digits (0911…, 911…, +251911…).",
        ),
    ] = None,
    status: UserStatus | None = None,
    sort: CustomerSort = CustomerSort.CREATED_AT_DESC,
) -> Page[CustomerSummaryOut]:
    """Customer accounts, newest first by default.

    Their orders: ``GET /admin/orders?customer_id=``.
    """
    return await service.list_customers(session, q=q, status=status, sort=sort, page=page)


@admin_router.get(
    "/{customer_id}", response_model=CustomerDetailOut, responses=_errors(401, 403, 404, 422)
)
async def get_customer(
    customer_id: uuid.UUID, _: CustomersView, session: SessionDep
) -> CustomerDetailOut:
    """One customer with order totals. 404 ``CUSTOMER_NOT_FOUND``."""
    return await service.get_customer(session, customer_id)


@admin_router.post(
    "/{customer_id}/suspend",
    response_model=CustomerDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def suspend_customer(
    customer_id: uuid.UUID,
    body: CustomerSuspendIn,
    actor: CustomersManage,
    session: SessionDep,
    now: NowDep,
) -> CustomerDetailOut:
    """``active`` -> ``suspended``: signed out everywhere, cannot sign in or order. Audited.

    409 ``INVALID_CUSTOMER_STATUS`` unless active.
    """
    return await service.set_suspended(
        session, actor, customer_id, suspended=True, reason=body.reason, now=now
    )


@admin_router.post(
    "/{customer_id}/reactivate",
    response_model=CustomerDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reactivate_customer(
    customer_id: uuid.UUID, actor: CustomersManage, session: SessionDep, now: NowDep
) -> CustomerDetailOut:
    """``suspended`` -> ``active``. Audited. 409 ``INVALID_CUSTOMER_STATUS`` unless suspended."""
    return await service.set_suspended(
        session, actor, customer_id, suspended=False, reason=None, now=now
    )
