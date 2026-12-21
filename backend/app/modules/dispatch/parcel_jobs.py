"""Parcels as courier jobs: the ``jobs.JobSource`` for AdamaGo Send.

A parcel searches for a courier while it is ``searching_courier`` without a
courier (its payment succeeded). The pickup point is the sender's; only
couriers whose vehicle can carry the size may be offered it, and on foot only
up to ``on_foot_max_km`` (``parcels.pricing.eligible_vehicle_types``, with
the settings version the parcel was priced with). Assigning a courier moves
it to ``courier_assigned``; taking the courier away (an admin) moves it back
to ``searching_courier``.
"""

import uuid
from datetime import datetime
from typing import Any, ClassVar, Final

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.modules.dispatch.jobs import CourierJob, GeoPoint, JobEvent, JobSource
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, JobKind
from app.modules.orders.state_machine import Actor
from app.modules.parcels import event_types, repository, state_machine
from app.modules.parcels.models import ParcelAttentionReason, ParcelOrder, ParcelStatus
from app.modules.parcels.pricing import eligible_vehicle_types
from app.modules.platform_settings.service import parcel_settings_of_version

_EVENT_TYPES: Final = {
    JobEvent.OFFERED: event_types.COURIER_OFFERED,
    JobEvent.OFFER_REVOKED: event_types.OFFER_REVOKED,
    JobEvent.ASSIGNED: event_types.COURIER_ASSIGNED,
    JobEvent.RESTARTED: event_types.DISPATCH_RESTARTED,
}


class ParcelJobs(JobSource[ParcelOrder]):
    kind: ClassVar[JobKind] = JobKind.PARCEL

    def __init__(self) -> None:
        super().__init__(DeliveryOffer.parcel_id, DispatchJob.parcel_id)

    async def lock(self, session: AsyncSession, job_id: uuid.UUID) -> ParcelOrder | None:
        return await repository.lock(session, job_id)

    def id_of(self, row: ParcelOrder) -> uuid.UUID:
        return row.id

    def courier_of(self, row: ParcelOrder) -> uuid.UUID | None:
        return row.courier_id

    def is_searching(self, row: ParcelOrder) -> bool:
        return row.status == ParcelStatus.SEARCHING_COURIER and row.courier_id is None

    def still_searching(self) -> ColumnElement[bool]:
        return repository.still_searching()

    async def searching_ids(self, session: AsyncSession, limit: int) -> list[uuid.UUID]:
        return await repository.searching_ids(session, limit)

    def busy(self, courier_id: uuid.UUID | InstrumentedAttribute[uuid.UUID]) -> ColumnElement[bool]:
        return repository.has_active_parcel(courier_id)

    async def active_job_id(self, session: AsyncSession, courier_id: uuid.UUID) -> uuid.UUID | None:
        return await repository.active_parcel_id(session, courier_id)

    async def describe(self, session: AsyncSession, row: ParcelOrder) -> CourierJob:
        pickup_lat, pickup_lng, drop_lat, drop_lng = await repository.coordinates(session, row.id)
        settings = await parcel_settings_of_version(session, row.settings_version)
        return CourierJob(
            id=row.id,
            kind=self.kind,
            pickup=GeoPoint(pickup_lat, pickup_lng),
            dropoff=GeoPoint(drop_lat, drop_lng),
            vehicle_types=frozenset(eligible_vehicle_types(row.distance_m, row.size, settings)),
            earning_santim=row.courier_earning_santim,
        )

    def needs_attention(self, row: ParcelOrder) -> bool:
        return row.needs_attention

    async def flag_no_courier(
        self, session: AsyncSession, row: ParcelOrder, now: datetime, meta: dict[str, Any]
    ) -> None:
        await state_machine.flag(
            session, row, ParcelAttentionReason.NO_COURIER_FOUND.value, Actor.system(), now, meta
        )

    async def record(
        self,
        session: AsyncSession,
        row: ParcelOrder,
        event: JobEvent,
        actor: Actor,
        meta: dict[str, Any],
    ) -> None:
        await state_machine.record_event(session, row, _EVENT_TYPES[event], actor, meta)

    async def assign(
        self,
        session: AsyncSession,
        row: ParcelOrder,
        courier_id: uuid.UUID,
        actor: Actor,
        *,
        clear_attention: bool = False,
    ) -> ParcelOrder:
        def set_courier(p: ParcelOrder) -> None:
            p.courier_id = courier_id
            if clear_attention:
                state_machine.clear_flag(p)

        if row.status == ParcelStatus.SEARCHING_COURIER:
            return await state_machine.transition(
                session, row.id, ParcelStatus.COURIER_ASSIGNED, actor, extra_changes=set_courier
            )
        # Another courier before pickup (an admin): a courier waiting at the pickup point
        # is replaced by one on the way there.
        if row.status == ParcelStatus.COURIER_AT_PICKUP:
            return await state_machine.transition(
                session, row.id, ParcelStatus.COURIER_ASSIGNED, actor, extra_changes=set_courier
            )
        set_courier(row)
        await repository.save(session)
        return row

    async def unassign(self, session: AsyncSession, row: ParcelOrder, actor: Actor) -> ParcelOrder:
        def unset_courier(p: ParcelOrder) -> None:
            p.courier_id = None
            state_machine.clear_flag(p)

        if row.status in state_machine.ASSIGNED_STATUSES:
            return await state_machine.transition(
                session, row.id, ParcelStatus.SEARCHING_COURIER, actor, extra_changes=unset_courier
            )
        unset_courier(row)
        await repository.save(session)
        return row


PARCEL_JOBS: Final = ParcelJobs()
