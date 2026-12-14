import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.cart import service
from app.modules.cart.schemas import CartItemAddIn, CartItemUpdateIn, CartOut
from app.modules.idempotency.dependencies import OptionalIdempotencyKeyHeader
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/cart", tags=["cart"])

# Carts are for customers; other roles get 403 FORBIDDEN.
Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("", response_model=CartOut, responses=_errors(401, 403))
async def get_cart(
    user: Customer, session: SessionDep, storage: StorageDep, settings: SettingsDep, now: NowDep
) -> CartOut:
    """The cart grouped by merchant, priced now, with each line's problems.

    Problems: ``PRODUCT_UNAVAILABLE``, ``PRICE_CHANGED`` (old and new unit
    price), ``MERCHANT_CLOSED``, ``OUT_OF_STOCK`` (with ``available_qty``) and
    ``OPTION_INVALID``. An empty cart is returned when there is none.
    """
    return await service.get_cart(session, storage, settings, user, now)


@router.post(
    "/items",
    response_model=CartOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def add_item(
    body: CartItemAddIn,
    user: Customer,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
    now: NowDep,
    idempotency_key: OptionalIdempotencyKeyHeader = None,
) -> CartOut:
    """Add a product; returns the whole cart.

    Clients must send an ``Idempotency-Key`` (a new one per tap, the same one
    when retrying it): a retried request with the same key and body returns
    the first response without adding again; the same key with a different
    body is 409 ``IDEMPOTENCY_KEY_REUSED``. Without the header (older
    clients) every request adds.

    The same product with the same options and note adds to that line's
    quantity (at most 50, else 422 ``QUANTITY_LIMIT_EXCEEDED``). Errors: 404
    ``PRODUCT_NOT_FOUND``; 409 ``PRODUCT_UNAVAILABLE``, ``OUT_OF_STOCK``,
    ``CART_MERCHANT_LIMIT_REACHED`` (items from 3 merchants already); 422
    ``OPTION_INVALID`` (unknown or unavailable option, ``details.option_ids``)
    and ``OPTION_SELECTION_INVALID`` (a group's min/max, ``details.groups``).
    """
    return await service.add_item(
        session, storage, settings, user, now, body, idempotency_key=idempotency_key
    )


@router.patch(
    "/items/{item_id}", response_model=CartOut, responses=_errors(401, 403, 404, 409, 422)
)
async def update_item(
    item_id: uuid.UUID,
    body: CartItemUpdateIn,
    user: Customer,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
    now: NowDep,
) -> CartOut:
    """Change a line's quantity, options or note; returns the whole cart.

    The line is validated again as when added and saved at the current price,
    which clears ``PRICE_CHANGED``. A line whose product can no longer be
    ordered gets 409 ``PRODUCT_UNAVAILABLE``: delete it instead.
    """
    return await service.update_item(session, storage, settings, user, now, item_id, body)


@router.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 403, 404, 422),
)
async def delete_item(item_id: uuid.UUID, user: Customer, session: SessionDep) -> None:
    """Remove a line; 404 ``CART_ITEM_NOT_FOUND`` for anyone else's."""
    await service.delete_item(session, user, item_id)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, responses=_errors(401, 403))
async def clear_cart(user: Customer, session: SessionDep) -> None:
    """Remove every line from the cart."""
    await service.clear_cart(session, user)
