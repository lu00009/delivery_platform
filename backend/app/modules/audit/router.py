import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import AuditView
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogOut
from app.modules.audit.service import AuditFilters, AuditSort

admin_router = APIRouter(prefix="/admin/audit-logs", tags=["admin: audit log"])

Text = Annotated[str | None, Query(min_length=1, max_length=100)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.get("", response_model=Page[AuditLogOut], responses=_errors(401, 403, 422))
async def list_audit_logs(
    _: AuditView,
    session: SessionDep,
    page: PageParamsDep,
    actor_user_id: uuid.UUID | None = None,
    actor: Annotated[
        str | None,
        Query(min_length=1, max_length=100, description="Part of the admin's email or name."),
    ] = None,
    entity_type: Text = None,
    entity_id: uuid.UUID | None = None,
    action: Text = None,
    from_date: Annotated[
        date | None, Query(alias="from", description="First local day, YYYY-MM-DD.")
    ] = None,
    to_date: Annotated[
        date | None, Query(alias="to", description="Last local day (inclusive).")
    ] = None,
    sort: AuditSort = AuditSort.CREATED_AT_DESC,
) -> Page[AuditLogOut]:
    """Admin actions, newest first by default. Days are Africa/Addis_Ababa days.

    422 ``INVALID_DATE_RANGE`` when ``from`` is after ``to``.
    """
    filters = AuditFilters(
        actor_user_id=actor_user_id,
        actor=actor,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        from_date=from_date,
        to_date=to_date,
    )
    return await service.list_entries(session, filters, sort, page)


@admin_router.get("/entity-types", response_model=list[str], responses=_errors(401, 403))
async def list_entity_types(_: AuditView, session: SessionDep) -> list[str]:
    """The entity types that have audit rows, for the filter."""
    return await service.entity_types(session)
