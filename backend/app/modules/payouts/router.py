import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import FinancePayout, FinanceView
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.merchants.router import MerchantIdQuery
from app.modules.payouts import service
from app.modules.payouts.models import PayoutPartyType, PayoutStatus
from app.modules.payouts.schemas import (
    CourierPayoutOut,
    MerchantPayoutOut,
    PartyBalanceOut,
    PayoutCreateIn,
    PayoutMarkPaidIn,
    PayoutOut,
)
from app.modules.users.models import User, UserRole

admin_router = APIRouter(prefix="/admin/payouts", tags=["admin: payouts"])
courier_router = APIRouter(prefix="/courier/payouts", tags=["courier earnings"])
merchant_router = APIRouter(prefix="/merchant/payouts", tags=["merchant earnings"])

CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]
# Payouts are the owner's business, like earnings: staff get 403 FORBIDDEN.
MerchantOwner = Annotated[User, Depends(require_roles(UserRole.MERCHANT_OWNER))]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.post(
    "",
    response_model=PayoutOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def create_payout(
    body: PayoutCreateIn,
    idempotency_key: IdempotencyKeyHeader,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> PayoutOut:
    """Reserve a payout for a merchant or courier (``requested``). Audited.

    ``Idempotency-Key`` is required. 404 ``MERCHANT_NOT_FOUND`` /
    ``COURIER_NOT_FOUND``; 409 ``PAYOUT_EXCEEDS_BALANCE`` when the amount is
    more than the party's ledger balance minus its payouts already requested
    (``details.available_santim``).
    """
    return await service.create_payout(session, actor, now, idempotency_key, body)


@admin_router.get(
    "/balances", response_model=Page[PartyBalanceOut], responses=_errors(401, 403, 422)
)
async def party_balances(
    _: FinanceView,
    session: SessionDep,
    page: PageParamsDep,
    party_type: PayoutPartyType,
    q: Annotated[str | None, Query(max_length=100, description="Part of the name.")] = None,
    nonzero_only: Annotated[
        bool, Query(description="Only parties with a balance or a requested payout.")
    ] = True,
) -> Page[PartyBalanceOut]:
    """Merchant or courier balances, largest first: what the platform owes each one.

    ``available_santim`` is what ``POST /admin/payouts`` may still take.
    """
    return await service.party_balances(session, party_type, page, q=q, nonzero_only=nonzero_only)


@admin_router.get("", response_model=Page[PayoutOut], responses=_errors(401, 403, 422))
async def list_payouts(
    _: FinanceView,
    session: SessionDep,
    page: PageParamsDep,
    status: PayoutStatus | None = None,
    party_type: PayoutPartyType | None = None,
    party_id: uuid.UUID | None = None,
) -> Page[PayoutOut]:
    """Payouts, newest first."""
    return await service.list_payouts(
        session, status=status, party_type=party_type, party_id=party_id, page=page
    )


@admin_router.get("/{payout_id}", response_model=PayoutOut, responses=_errors(401, 403, 404, 422))
async def get_payout(payout_id: uuid.UUID, _: FinanceView, session: SessionDep) -> PayoutOut:
    return await service.get_payout(session, payout_id)


@admin_router.post(
    "/{payout_id}/mark-paid",
    response_model=PayoutOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def mark_paid(
    payout_id: uuid.UUID,
    body: PayoutMarkPaidIn,
    idempotency_key: IdempotencyKeyHeader,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> PayoutOut:
    """Record that the money was sent (bank or Telebirr, with its reference). Audited.

    Writes the payout's ledger entries. ``Idempotency-Key`` is required: a
    retry with the same key and body returns the first response. 409
    ``INVALID_PAYOUT_STATUS`` unless the payout is ``requested`` (a payout is
    never paid twice); 409 ``PAYOUT_EXCEEDS_BALANCE`` if the balance has
    dropped below the amount.
    """
    return await service.mark_paid(session, actor, payout_id, body, now, idempotency_key)


@admin_router.post(
    "/{payout_id}/cancel",
    response_model=PayoutOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def cancel_payout(
    payout_id: uuid.UUID, actor: FinancePayout, session: SessionDep, now: NowDep
) -> PayoutOut:
    """Cancel a ``requested`` payout, releasing its amount. Audited.

    409 ``INVALID_PAYOUT_STATUS`` unless it is ``requested``.
    """
    return await service.cancel_payout(session, actor, payout_id, now)


@courier_router.get(
    "", response_model=Page[CourierPayoutOut], responses=_errors(401, 403, 404, 422)
)
async def courier_payouts(
    user: CourierUser, session: SessionDep, page: PageParamsDep
) -> Page[CourierPayoutOut]:
    """The calling courier's payouts (requested, paid, cancelled), newest first.

    404 ``COURIER_NOT_FOUND`` without a courier profile.
    """
    return await service.list_courier_payouts(session, user, page)


@merchant_router.get(
    "", response_model=Page[MerchantPayoutOut], responses=_errors(401, 403, 404, 422)
)
async def merchant_payouts(
    user: MerchantOwner,
    session: SessionDep,
    page: PageParamsDep,
    merchant_id: MerchantIdQuery = None,
) -> Page[MerchantPayoutOut]:
    """The owner's merchant's payouts (requested, paid, cancelled), newest first.

    404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not own; 422
    ``MERCHANT_ID_REQUIRED`` when they own several and sent none.
    """
    return await service.list_merchant_payouts(session, user, merchant_id, page)
