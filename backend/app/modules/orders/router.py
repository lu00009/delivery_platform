import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.orders import service
from app.modules.orders.schemas import CancelIn, OrderDetailOut, OrderSummaryOut
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/orders", tags=["orders"])

Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("", response_model=Page[OrderSummaryOut], responses=_errors(401, 403, 422))
async def list_orders(
    user: Customer, session: SessionDep, page: PageParamsDep
) -> Page[OrderSummaryOut]:
    """The customer's own orders, newest first."""
    return await service.list_orders(session, user, page)


@router.get("/{order_id}", response_model=OrderDetailOut, responses=_errors(401, 403, 404, 422))
async def get_order(order_id: uuid.UUID, user: Customer, session: SessionDep) -> OrderDetailOut:
    """One of the customer's orders with its status timeline (oldest change first).

    404 ``ORDER_NOT_FOUND`` for a missing order or another customer's.
    """
    return await service.get_order(session, user, order_id)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def cancel_order(
    order_id: uuid.UUID, body: CancelIn, user: Customer, session: SessionDep
) -> OrderDetailOut:
    """Cancel the order while it is ``pending_payment`` or ``payment_confirmed``.

    Once the merchant has accepted (or the order is final) the answer is 409
    ``INVALID_TRANSITION``; ``details.allowed_next_statuses`` lists what the
    customer may still do (nothing). A merchant accepting at the same moment
    and this call are serialised on the order row: exactly one wins.
    """
    return await service.cancel_order(session, user, order_id, body)
