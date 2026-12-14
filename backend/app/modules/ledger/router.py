from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.ledger import service
from app.modules.ledger.schemas import (
    CourierEarningsOut,
    CustomerBalanceOut,
    MerchantEarningsOut,
)
from app.modules.merchants.router import MerchantIdQuery
from app.modules.users.models import User, UserRole

merchant_router = APIRouter(prefix="/merchant/earnings", tags=["merchant earnings"])
courier_router = APIRouter(prefix="/courier/earnings", tags=["courier earnings"])
admin_router = APIRouter(prefix="/admin/ledger", tags=["admin: ledger"])

# Earnings are the owner's business: staff get 403 FORBIDDEN.
MerchantOwner = Annotated[User, Depends(require_roles(UserRole.MERCHANT_OWNER))]
CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]
Admin = Annotated[User, Depends(require_roles(UserRole.ADMIN))]
FromDate = Annotated[date, Query(alias="from", description="First local day, YYYY-MM-DD.")]
ToDate = Annotated[date, Query(alias="to", description="Last local day (inclusive).")]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@merchant_router.get("", response_model=MerchantEarningsOut, responses=_errors(401, 403, 404, 422))
async def merchant_earnings(
    user: MerchantOwner,
    session: SessionDep,
    from_date: FromDate,
    to_date: ToDate,
    merchant_id: MerchantIdQuery = None,
) -> MerchantEarningsOut:
    """Daily earnings of the owner's merchant from the ledger, ``from`` to ``to`` inclusive.

    Days are Africa/Addis_Ababa days; every day of the range is listed.
    Orders count on the day they were delivered. ``net`` is subtotal minus
    commission, plus refund reversals; ``pending_payout_santim`` is the
    current balance not yet paid out. 422 ``INVALID_DATE_RANGE`` when
    ``from`` is after ``to`` or the range is longer than 366 days; 404
    ``MERCHANT_NOT_FOUND``.
    """
    return await service.merchant_earnings(session, user, merchant_id, from_date, to_date)


@courier_router.get("", response_model=CourierEarningsOut, responses=_errors(401, 403, 404, 422))
async def courier_earnings(
    user: CourierUser, session: SessionDep, from_date: FromDate, to_date: ToDate
) -> CourierEarningsOut:
    """Daily delivery earnings of the calling courier, like ``GET /merchant/earnings``.

    ``gross`` is the courier's share of delivery fees; ``commission`` is
    always zero. 404 ``COURIER_NOT_FOUND`` without a courier profile.
    """
    return await service.courier_earnings(session, user, from_date, to_date)


@admin_router.get(
    "/customer-balances",
    response_model=Page[CustomerBalanceOut],
    responses=_errors(401, 403, 422),
)
async def customer_balances(
    _admin: Admin, session: SessionDep, page: PageParamsDep
) -> Page[CustomerBalanceOut]:
    """Customer accounts with a non-zero ledger balance, largest first (admins only).

    A positive balance is money a customer paid that was neither delivered
    nor refunded nor settled; after every final order it should be zero, so
    any row here needs a look.
    """
    return await service.customer_balances(session, page)
