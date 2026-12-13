import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status

from app.core.errors import ErrorResponse
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.reviews import service
from app.modules.reviews.schemas import ReviewCreateIn, ReviewOut
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/orders", tags=["reviews"])

Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.post(
    "/{order_id}/reviews",
    response_model=ReviewOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def create_review(
    order_id: uuid.UUID, body: ReviewCreateIn, user: Customer, session: SessionDep, now: NowDep
) -> ReviewOut:
    """Rate the order's merchant or courier (1 to 5, optional comment up to 500 characters).

    Once per order and target, only once the order is delivered and within 7
    days of delivery. 404 ``ORDER_NOT_FOUND`` (also another customer's order);
    409 ``ORDER_NOT_DELIVERED``, ``REVIEW_WINDOW_CLOSED``,
    ``REVIEW_ALREADY_EXISTS``, ``NO_COURIER_TO_REVIEW``. The target's
    ``rating_avg`` and ``rating_count`` are updated in the same transaction.
    """
    return await service.create_review(session, user, order_id, body, now)
