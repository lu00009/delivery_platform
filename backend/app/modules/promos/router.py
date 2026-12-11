import uuid
from typing import Any

from fastapi import APIRouter, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.audit.dependencies import AdminActorDep
from app.modules.promos import service
from app.modules.promos.schemas import PromoCodeCreateIn, PromoCodeOut, PromoCodeUpdateIn

admin_router = APIRouter(prefix="/admin/promo-codes", tags=["admin: promo codes"])


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.get("", response_model=Page[PromoCodeOut], responses=_errors(401, 403, 422))
async def list_codes(
    _: AdminActorDep, session: SessionDep, page: PageParamsDep
) -> Page[PromoCodeOut]:
    """Every promo code, newest first, with ``used_count``."""
    return await service.list_codes(session, page)


@admin_router.get("/{promo_id}", response_model=PromoCodeOut, responses=_errors(401, 403, 404, 422))
async def get_code(promo_id: uuid.UUID, _: AdminActorDep, session: SessionDep) -> PromoCodeOut:
    return await service.get_code(session, promo_id)


@admin_router.post(
    "",
    response_model=PromoCodeOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 409, 422),
)
async def create_code(
    body: PromoCodeCreateIn, actor: AdminActorDep, session: SessionDep
) -> PromoCodeOut:
    """``code`` is stored upper case; 409 ``PROMO_CODE_TAKEN``. Audited."""
    return await service.create_code(session, actor, body)


@admin_router.patch(
    "/{promo_id}", response_model=PromoCodeOut, responses=_errors(401, 403, 404, 422)
)
async def update_code(
    promo_id: uuid.UUID, body: PromoCodeUpdateIn, actor: AdminActorDep, session: SessionDep
) -> PromoCodeOut:
    """Only the fields sent change; the result is validated as a whole. Audited."""
    return await service.update_code(session, actor, promo_id, body)


@admin_router.delete(
    "/{promo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 403, 404, 409, 422),
)
async def delete_code(promo_id: uuid.UUID, actor: AdminActorDep, session: SessionDep) -> None:
    """Only a code no checkout used (409 ``PROMO_CODE_IN_USE``); else set ``is_active`` false."""
    await service.delete_code(session, actor, promo_id)
