import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import HTMLResponse
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.admins.dependencies import FinancePayout, FinanceView
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.payments import dev_checkout, service
from app.modules.payments.models import PaymentProviderName, PaymentStatus, RefundStatus
from app.modules.payments.providers import FakeOutcome, PaymentProvider, build_provider
from app.modules.payments.schemas import (
    AdminPaymentOut,
    PaymentInitiateIn,
    PaymentInitiateOut,
    PaymentStatusOut,
    RefundMarkProcessedIn,
    RefundOut,
    WebhookAckOut,
)
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/payments", tags=["payments"])
admin_router = APIRouter(prefix="/admin/refunds", tags=["admin: refunds"])
admin_payments_router = APIRouter(prefix="/admin/payments", tags=["admin: payments"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
RedisDep = Annotated[Redis, Depends(get_redis)]
Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]


def get_payment_provider(settings: SettingsDep, redis: RedisDep) -> PaymentProvider:
    return build_provider(settings, redis)


ProviderDep = Annotated[PaymentProvider, Depends(get_payment_provider)]
FakeTxRef = Annotated[str, Path(pattern=r"^DP-[0-9a-f]{32}$")]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.post(
    "/initiate", response_model=PaymentInitiateOut, responses=_errors(401, 403, 404, 409, 422, 502)
)
async def initiate(
    body: PaymentInitiateIn,
    idempotency_key: IdempotencyKeyHeader,
    user: Customer,
    session: SessionDep,
    provider: ProviderDep,
    now: NowDep,
) -> PaymentInitiateOut:
    """Start paying for a checkout: returns the provider's checkout URL.

    Only the customer who placed the checkout (else 404
    ``CHECKOUT_GROUP_NOT_FOUND``), only while every order is
    ``pending_payment`` (409 ``ORDERS_NOT_PAYABLE``). An open payment for the
    checkout is returned again rather than a second one created; a closed one
    is 409 ``PAYMENT_ALREADY_CLOSED``. ``Idempotency-Key`` is required. 502
    ``PAYMENT_PROVIDER_ERROR`` when the provider cannot be reached (nothing is
    saved; retry).
    """
    return await service.initiate(session, provider, user, now, idempotency_key, body)


@router.get(
    "/{payment_id}/status", response_model=PaymentStatusOut, responses=_errors(401, 403, 404, 422)
)
async def payment_status(
    payment_id: uuid.UUID, user: Customer, session: SessionDep
) -> PaymentStatusOut:
    """Poll after the checkout page redirects back; the redirect itself proves nothing.

    The payment becomes ``succeeded`` only after the server verified it with
    the provider. Another customer's payment is 404 ``PAYMENT_NOT_FOUND``.
    """
    return await service.get_status(session, user, payment_id)


@router.post("/webhooks/chapa", response_model=WebhookAckOut, responses=_errors(401))
async def chapa_webhook(
    request: Request, session: SessionDep, settings: SettingsDep
) -> WebhookAckOut:
    """Chapa's webhook, signed with HMAC-SHA256 in ``x-chapa-signature`` or ``chapa-signature``.

    Every call is stored. A bad signature is 401 ``INVALID_WEBHOOK_SIGNATURE``;
    otherwise 200 at once, and a worker verifies the transaction with Chapa
    before acting on it.
    """
    body = await request.body()
    return await service.receive_chapa_webhook(session, settings, body, request.headers)


@router.get("/callbacks/chapa", response_model=WebhookAckOut)
async def chapa_callback(
    request: Request,
    session: SessionDep,
    trx_ref: Annotated[str | None, Query(max_length=64)] = None,
    tx_ref: Annotated[str | None, Query(max_length=64)] = None,
) -> WebhookAckOut:
    """Chapa's ``callback_url`` (unsigned): only queues a verification with Chapa.

    Its ``status`` is never read.
    """
    reference = service.callback_tx_ref(trx_ref or tx_ref, await request.body())
    return await service.receive_chapa_callback(session, reference)


# ---------------------------------------------------------------------------
# Dev only: the fake provider's checkout page (404 unless PAYMENT_PROVIDER=fake)


@router.get("/fake/{tx_ref}", response_class=HTMLResponse, include_in_schema=False)
async def fake_checkout_page(
    tx_ref: FakeTxRef, session: SessionDep, settings: SettingsDep
) -> HTMLResponse:
    payment = await dev_checkout.find_payment(session, settings, tx_ref)
    return HTMLResponse(dev_checkout.checkout_page(payment))


@router.post("/fake/{tx_ref}/{outcome}", response_class=HTMLResponse, include_in_schema=False)
async def fake_checkout_complete(
    tx_ref: FakeTxRef,
    outcome: FakeOutcome,
    session: SessionDep,
    settings: SettingsDep,
    provider: ProviderDep,
    now: NowDep,
) -> HTMLResponse:
    payment = await dev_checkout.complete(session, settings, provider, tx_ref, outcome, now)
    return HTMLResponse(dev_checkout.result_page(payment, settings))


# ---------------------------------------------------------------------------
# Admin


@admin_router.get("", response_model=Page[RefundOut], responses=_errors(401, 403, 422))
async def list_refunds(
    _: FinanceView,
    session: SessionDep,
    page: PageParamsDep,
    status: RefundStatus | None = None,
) -> Page[RefundOut]:
    """Refunds, newest first. ``manual_required`` and ``failed`` ones are to do by hand."""
    return await service.list_refunds(session, status, page)


@admin_router.post(
    "/{refund_id}/mark-refunded",
    response_model=RefundOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def mark_refunded(
    refund_id: uuid.UUID,
    body: RefundMarkProcessedIn,
    idempotency_key: IdempotencyKeyHeader,
    actor: FinancePayout,
    session: SessionDep,
    now: NowDep,
) -> RefundOut:
    """Record that a ``manual_required`` or ``failed`` refund was sent by hand. Audited.

    ``Idempotency-Key`` is required: a retry with the same key and body
    returns the first response. 409 ``INVALID_REFUND_STATUS`` for any other
    status (a refund is never marked twice).
    """
    return await service.mark_refund_processed(
        session, actor, refund_id, body, now, idempotency_key
    )


@admin_payments_router.get(
    "", response_model=Page[AdminPaymentOut], responses=_errors(401, 403, 422)
)
async def list_payments(
    _: FinanceView,
    session: SessionDep,
    page: PageParamsDep,
    status: PaymentStatus | None = None,
    provider: PaymentProviderName | None = None,
    q: Annotated[
        str | None,
        Query(max_length=128, description="Exact tx_ref, provider reference or order code."),
    ] = None,
    from_date: Annotated[
        date | None, Query(description="Created on or after this day (Africa/Addis_Ababa).")
    ] = None,
    to_date: Annotated[
        date | None, Query(description="Created on or before this day (Africa/Addis_Ababa).")
    ] = None,
) -> Page[AdminPaymentOut]:
    """Payment attempts, newest first. 422 ``INVALID_DATE_RANGE`` if from_date > to_date."""
    return await service.list_payments_for_admin(
        session, page, status=status, provider=provider, q=q, from_date=from_date, to_date=to_date
    )
