from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.auth.errors import PhoneRequired
from app.modules.browse.router import NowDep
from app.modules.checkout import service
from app.modules.checkout.schemas import PlaceIn, PlaceOut, QuoteIn, QuoteOut
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/checkout", tags=["checkout"])

RedisDep = Annotated[Redis, Depends(get_redis)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def require_checkout_customer(
    user: Annotated[User, Depends(require_roles(UserRole.CUSTOMER))],
) -> User:
    """A customer (else 403 ``FORBIDDEN``) with a verified phone (else 403 ``PHONE_REQUIRED``)."""
    if not user.phone_verified:
        raise PhoneRequired()
    return user


Customer = Annotated[User, Depends(require_checkout_customer)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.post("/quote", response_model=QuoteOut, responses=_errors(401, 403, 404, 409, 422, 502))
async def quote(
    body: QuoteIn,
    user: Customer,
    session: SessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    now: NowDep,
) -> QuoteOut:
    """Price the cart for a saved address; the quote is valid for 10 minutes.

    One group per merchant: subtotal, delivery fee (road distance = straight
    line x 1.3), service fee, promo discount (split by subtotal) and total.
    Errors: 404 ``ADDRESS_NOT_FOUND``; 409 ``CART_EMPTY``, ``MERCHANT_CLOSED``
    (``details.merchant_ids``), ``CART_HAS_PROBLEMS`` (``details.items``, with
    the codes ``GET /cart`` reports), ``PROMO_USAGE_LIMIT_REACHED``,
    ``PROMO_PER_USER_LIMIT_REACHED``; 422 ``ADDRESS_NOT_SERVED``,
    ``DELIVERY_TOO_FAR``, ``BELOW_MIN_ORDER``, ``PROMO_CODE_INVALID``
    (``details.reason``), ``PROMO_MIN_SUBTOTAL_NOT_MET``.
    """
    return await service.quote(session, redis, settings, user, now, body)


@router.post(
    "/place",
    response_model=PlaceOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422, 502),
)
async def place(
    body: PlaceIn,
    idempotency_key: IdempotencyKeyHeader,
    user: Customer,
    session: SessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    now: NowDep,
) -> PlaceOut:
    """Place the quoted cart: one order per merchant, all ``pending_payment``.

    ``Idempotency-Key`` is required. Retrying with the same key and body
    within 24 h returns the first response; the same key with another body is
    409 ``IDEMPOTENCY_KEY_REUSED``. Stock and availability are checked again
    with the products locked, and every amount must equal the quote: 409
    ``QUOTE_EXPIRED`` (quote again), ``QUOTE_CHANGED`` (quote again),
    ``CART_HAS_PROBLEMS``, ``MERCHANT_CLOSED``, ``CART_EMPTY`` and the promo
    limit errors. The cart is emptied.
    """
    return await service.place(session, redis, settings, user, now, idempotency_key, body)
