"""Complaints filed by customers, merchants (owners and staff) and couriers, handled by admins.

A complaint may name an order the filer is party to: the customer who
placed it, staff of its merchant, its assigned courier (anyone else gets 404
``ORDER_NOT_FOUND``, like a missing order). Filers see only their own
complaints (404 ``COMPLAINT_NOT_FOUND`` otherwise).

Admins assign complaints and move them through ``TRANSITIONS``; closing one
(``resolved`` or ``rejected``) needs a resolution note. Each change locks the
complaint, writes a ``complaint_events`` row and is audited.
"""

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.complaints import repository
from app.modules.complaints.errors import (
    AssigneeNotAdmin,
    ComplaintClosed,
    ComplaintNotFound,
    InvalidComplaintTransition,
    ResolutionNoteRequired,
)
from app.modules.complaints.models import (
    Complaint,
    ComplaintCategory,
    ComplaintEvent,
    ComplaintEventType,
    ComplaintPartyRole,
    ComplaintStatus,
)
from app.modules.complaints.schemas import (
    ComplaintAssignIn,
    ComplaintCreateIn,
    ComplaintDetailOut,
    ComplaintEventOut,
    ComplaintLinkOrderIn,
    ComplaintNoteIn,
    ComplaintOut,
    ComplaintStatusIn,
)
from app.modules.orders import repository as orders_repository
from app.modules.orders.errors import OrderNotFound
from app.modules.users.models import User, UserRole, UserStatus

S = ComplaintStatus
TRANSITIONS: Final[Mapping[ComplaintStatus, frozenset[ComplaintStatus]]] = {
    S.OPEN: frozenset({S.IN_PROGRESS, S.RESOLVED, S.REJECTED}),
    S.IN_PROGRESS: frozenset({S.RESOLVED, S.REJECTED}),
    S.RESOLVED: frozenset(),
    S.REJECTED: frozenset(),
}
CLOSED_STATUSES: Final = frozenset({S.RESOLVED, S.REJECTED})
AUDIT_ENTITY_TYPE = "complaint"

_FILER_ROLES: Final[Mapping[UserRole, ComplaintPartyRole]] = {
    UserRole.CUSTOMER: ComplaintPartyRole.CUSTOMER,
    UserRole.MERCHANT_OWNER: ComplaintPartyRole.MERCHANT,
    UserRole.MERCHANT_STAFF: ComplaintPartyRole.MERCHANT,
    UserRole.COURIER: ComplaintPartyRole.COURIER,
}
FILER_USER_ROLES: Final = tuple(_FILER_ROLES)


def complaint_out(complaint: Complaint) -> ComplaintOut:
    return ComplaintOut(
        id=complaint.id,
        created_by_user_id=complaint.created_by_user_id,
        created_by_role=complaint.created_by_role,
        order_id=complaint.order_id,
        category=complaint.category,
        description=complaint.description,
        status=complaint.status,
        assigned_admin_id=complaint.assigned_admin_id,
        resolution_note=complaint.resolution_note,
        closed_at=complaint.closed_at,
        created_at=complaint.created_at,
        updated_at=complaint.updated_at,
    )


# Events only admins see: their internal notes.
ADMIN_ONLY_EVENTS: Final = frozenset({ComplaintEventType.NOTE_ADDED})


async def _detail_out(
    session: AsyncSession, complaint: Complaint, *, for_admin: bool
) -> ComplaintDetailOut:
    """The complaint with its history. Filers never see internal notes nor who acted."""
    events = await repository.events_of(session, complaint.id)
    return ComplaintDetailOut(
        **complaint_out(complaint).model_dump(),
        events=[
            ComplaintEventOut(
                event_type=e.event_type,
                actor_role=e.actor_role,
                actor_user_id=e.actor_user_id if for_admin else None,
                from_status=e.from_status,
                to_status=e.to_status,
                assigned_admin_id=e.assigned_admin_id,
                note=e.note,
                order_id=e.order_id,
                created_at=e.created_at,
            )
            for e in events
            if for_admin or e.event_type not in ADMIN_ONLY_EVENTS
        ],
    )


def _snapshot(complaint: Complaint) -> dict[str, object]:
    return {
        "status": complaint.status.value,
        "assigned_admin_id": str(complaint.assigned_admin_id)
        if complaint.assigned_admin_id
        else None,
    }


async def _require_order_party(
    session: AsyncSession, user: User, role: ComplaintPartyRole, order_id: uuid.UUID
) -> None:
    order = await repository.get_order(session, order_id)
    allowed = False
    if order is not None:
        match role:
            case ComplaintPartyRole.CUSTOMER:
                allowed = order.customer_id == user.id
            case ComplaintPartyRole.MERCHANT:
                allowed = await orders_repository.is_merchant_staff(
                    session, order.merchant_id, user.id
                )
            case ComplaintPartyRole.COURIER:
                allowed = (
                    order.courier_id is not None
                    and await orders_repository.courier_user_id(session, order.courier_id)
                    == user.id
                )
    if not allowed:
        raise OrderNotFound(details={"order_id": str(order_id)})


# ---------------------------------------------------------------------------
# Filers


async def create_complaint(
    session: AsyncSession, user: User, data: ComplaintCreateIn
) -> ComplaintDetailOut:
    role = _FILER_ROLES[user.role]  # the router lets only these roles in
    if data.order_id is not None:
        await _require_order_party(session, user, role, data.order_id)
    complaint = await repository.add(
        session,
        Complaint(
            created_by_user_id=user.id,
            created_by_role=role,
            order_id=data.order_id,
            category=data.category,
            description=data.description,
            status=S.OPEN,
        ),
    )
    await repository.add_event(
        session,
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type=ComplaintEventType.CREATED,
            actor_user_id=user.id,
            actor_role=role,
            to_status=S.OPEN,
        ),
    )
    return await _detail_out(session, complaint, for_admin=False)


async def list_my_complaints(
    session: AsyncSession, user: User, page: PageParams
) -> Page[ComplaintOut]:
    rows = await repository.list_for_creator(
        session, user.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([complaint_out(c) for c in rows])


async def get_my_complaint(
    session: AsyncSession, user: User, complaint_id: uuid.UUID
) -> ComplaintDetailOut:
    complaint = await repository.get_for_creator(session, complaint_id, user.id)
    if complaint is None:
        raise ComplaintNotFound(details={"complaint_id": str(complaint_id)})
    return await _detail_out(session, complaint, for_admin=False)


# ---------------------------------------------------------------------------
# Admins


async def list_complaints(
    session: AsyncSession,
    *,
    status: ComplaintStatus | None,
    assigned_admin_id: uuid.UUID | None,
    page: PageParams,
    category: ComplaintCategory | None = None,
    order_id: uuid.UUID | None = None,
    unassigned: bool = False,
) -> Page[ComplaintOut]:
    rows = await repository.list_all(
        session,
        status=status,
        assigned_admin_id=assigned_admin_id,
        category=category,
        order_id=order_id,
        unassigned=unassigned,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([complaint_out(c) for c in rows])


async def get_complaint(session: AsyncSession, complaint_id: uuid.UUID) -> ComplaintDetailOut:
    complaint = await repository.get(session, complaint_id)
    if complaint is None:
        raise ComplaintNotFound(details={"complaint_id": str(complaint_id)})
    return await _detail_out(session, complaint, for_admin=True)


async def _lock(session: AsyncSession, complaint_id: uuid.UUID) -> Complaint:
    complaint = await repository.lock(session, complaint_id)
    if complaint is None:
        raise ComplaintNotFound(details={"complaint_id": str(complaint_id)})
    return complaint


async def assign(
    session: AsyncSession, actor: AdminActor, complaint_id: uuid.UUID, data: ComplaintAssignIn
) -> ComplaintDetailOut:
    """Assign the complaint to an admin (the caller by default). Closed complaints: 409."""
    admin_id = data.admin_id or actor.user.id
    if admin_id != actor.user.id:
        assignee = await repository.get_user(session, admin_id)
        if (
            assignee is None
            or assignee.role != UserRole.ADMIN
            or assignee.status != UserStatus.ACTIVE
        ):
            raise AssigneeNotAdmin(details={"admin_id": str(admin_id)})
    complaint = await _lock(session, complaint_id)
    if complaint.status in CLOSED_STATUSES:
        raise ComplaintClosed(details={"status": complaint.status.value})
    before = _snapshot(complaint)
    complaint.assigned_admin_id = admin_id
    await repository.save(session)
    await repository.add_event(
        session,
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type=ComplaintEventType.ASSIGNED,
            actor_user_id=actor.user.id,
            actor_role=ComplaintPartyRole.ADMIN,
            assigned_admin_id=admin_id,
        ),
    )
    await record_admin_action(
        session,
        actor,
        action="complaint.assign",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=complaint.id,
        before=before,
        after=_snapshot(complaint),
    )
    return await _detail_out(session, complaint, for_admin=True)


async def change_status(
    session: AsyncSession,
    actor: AdminActor,
    complaint_id: uuid.UUID,
    data: ComplaintStatusIn,
    now: datetime,
) -> ComplaintDetailOut:
    """Move the complaint along ``TRANSITIONS``; closing it needs ``resolution_note``."""
    if data.status in CLOSED_STATUSES and data.resolution_note is None:
        raise ResolutionNoteRequired(details={"requested_status": data.status.value})
    complaint = await _lock(session, complaint_id)
    current = complaint.status
    if data.status not in TRANSITIONS[current]:
        raise InvalidComplaintTransition(
            details={
                "current_status": current.value,
                "requested_status": data.status.value,
                "allowed_next_statuses": [s.value for s in S if s in TRANSITIONS[current]],
            }
        )
    before = _snapshot(complaint)
    complaint.status = data.status
    if data.status in CLOSED_STATUSES:
        complaint.resolution_note = data.resolution_note
        complaint.closed_at = now
    if complaint.assigned_admin_id is None:
        # Whoever works on an unassigned complaint takes it.
        complaint.assigned_admin_id = actor.user.id
    await repository.save(session)
    await repository.add_event(
        session,
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type=ComplaintEventType.STATUS_CHANGED,
            actor_user_id=actor.user.id,
            actor_role=ComplaintPartyRole.ADMIN,
            from_status=current,
            to_status=data.status,
            assigned_admin_id=complaint.assigned_admin_id,
            note=data.resolution_note,
        ),
    )
    await record_admin_action(
        session,
        actor,
        action="complaint.status",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=complaint.id,
        before=before,
        after=_snapshot(complaint),
    )
    return await _detail_out(session, complaint, for_admin=True)


async def add_note(
    session: AsyncSession, actor: AdminActor, complaint_id: uuid.UUID, data: ComplaintNoteIn
) -> ComplaintDetailOut:
    """Add an internal note (also on a closed complaint). Audited; the filer never sees it."""
    complaint = await _lock(session, complaint_id)
    event = await repository.add_event(
        session,
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type=ComplaintEventType.NOTE_ADDED,
            actor_user_id=actor.user.id,
            actor_role=ComplaintPartyRole.ADMIN,
            note=data.note,
        ),
    )
    # A new event is a change to the complaint: the inbox sorts and refreshes on it.
    complaint.updated_at = event.created_at
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action="complaint.note",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=complaint.id,
        before=None,
        after={"note": data.note},
    )
    return await _detail_out(session, complaint, for_admin=True)


async def link_order(
    session: AsyncSession, actor: AdminActor, complaint_id: uuid.UUID, data: ComplaintLinkOrderIn
) -> ComplaintDetailOut:
    """Link the complaint to an order, or unlink it (null). Audited.

    404 ``ORDER_NOT_FOUND``; 409 ``COMPLAINT_CLOSED`` once resolved or rejected.
    """
    if data.order_id is not None and await repository.get_order(session, data.order_id) is None:
        raise OrderNotFound(details={"order_id": str(data.order_id)})
    complaint = await _lock(session, complaint_id)
    if complaint.status in CLOSED_STATUSES:
        raise ComplaintClosed(details={"status": complaint.status.value})
    before = {"order_id": str(complaint.order_id) if complaint.order_id else None}
    complaint.order_id = data.order_id
    await repository.save(session)
    await repository.add_event(
        session,
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type=ComplaintEventType.ORDER_LINKED,
            actor_user_id=actor.user.id,
            actor_role=ComplaintPartyRole.ADMIN,
            order_id=data.order_id,
        ),
    )
    await record_admin_action(
        session,
        actor,
        action="complaint.link_order",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=complaint.id,
        before=before,
        after={"order_id": str(data.order_id) if data.order_id else None},
    )
    return await _detail_out(session, complaint, for_admin=True)
