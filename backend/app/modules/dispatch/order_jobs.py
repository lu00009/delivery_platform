"""Orders as courier jobs: the ``jobs.JobSource`` for marketplace orders.

An order searches for a courier while ``dispatch_status`` is ``searching`` and
the merchant still has it (``accepted`` to ``ready_for_pickup``). The pickup
point is the merchant; any vehicle may carry it. Assigning a courier sets
``courier_id`` and ``dispatch_status`` ``assigned``; an order already
``ready_for_pickup`` also moves to ``courier_assigned``, in the same UPDATE.
"""

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any, ClassVar, Final

from sqlalchemy import ColumnElement, Float, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.modules.dispatch import repository
from app.modules.dispatch.jobs import CourierJob, GeoPoint, JobEvent, JobSource
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, JobKind
from app.modules.dispatch.repository import DISPATCHABLE_STATUSES
from app.modules.merchants.models import Merchant
from app.modules.orders import attention, event_types, state_machine
from app.modules.orders import repository as orders_repository
from app.modules.orders.models import AttentionReason, DispatchStatus, Order, OrderStatus
from app.modules.orders.state_machine import Actor

_EVENT_TYPES: Final = {
    JobEvent.OFFERED: event_types.COURIER_OFFERED,
    JobEvent.OFFER_REVOKED: event_types.OFFER_REVOKED,
    JobEvent.ASSIGNED: event_types.COURIER_ASSIGNED,
    JobEvent.RESTARTED: event_types.DISPATCH_RESTARTED,
}


class OrderJobs(JobSource[Order]):
    kind: ClassVar[JobKind] = JobKind.ORDER

    def __init__(self) -> None:
        super().__init__(DeliveryOffer.order_id, DispatchJob.order_id)

    async def lock(self, session: AsyncSession, job_id: uuid.UUID) -> Order | None:
        # Looked up on the module at each call (tests replace it to stage races).
        return await orders_repository.lock_order(session, job_id)

    def id_of(self, row: Order) -> uuid.UUID:
        return row.id

    def courier_of(self, row: Order) -> uuid.UUID | None:
        return row.courier_id

    def is_searching(self, row: Order) -> bool:
        return (
            row.dispatch_status == DispatchStatus.SEARCHING and row.status in DISPATCHABLE_STATUSES
        )

    def still_searching(self) -> ColumnElement[bool]:
        return repository.order_still_searching()

    async def searching_ids(self, session: AsyncSession, limit: int) -> list[uuid.UUID]:
        return await repository.searching_order_ids(session, limit)

    def busy(self, courier_id: uuid.UUID | InstrumentedAttribute[uuid.UUID]) -> ColumnElement[bool]:
        return repository.has_active_order(courier_id)

    async def active_job_id(self, session: AsyncSession, courier_id: uuid.UUID) -> uuid.UUID | None:
        return await repository.active_order_id(session, courier_id)

    async def describe(self, session: AsyncSession, row: Order) -> CourierJob:
        shop = func.geometry(Merchant.location)
        drop_off = func.geometry(Order.delivery_location)
        shop_lat, shop_lng, drop_lat, drop_lng = (
            await session.execute(
                select(
                    func.ST_Y(shop, type_=Float),
                    func.ST_X(shop, type_=Float),
                    func.ST_Y(drop_off, type_=Float),
                    func.ST_X(drop_off, type_=Float),
                )
                .join(Merchant, Merchant.id == Order.merchant_id)
                .where(Order.id == row.id)
            )
        ).one()
        return CourierJob(
            id=row.id,
            kind=self.kind,
            pickup=GeoPoint(float(shop_lat), float(shop_lng)),
            dropoff=GeoPoint(float(drop_lat), float(drop_lng)),
            vehicle_types=None,
            earning_santim=row.courier_earning_santim,
        )

    def needs_attention(self, row: Order) -> bool:
        return row.needs_attention

    async def flag_no_courier(
        self, session: AsyncSession, row: Order, now: datetime, meta: dict[str, Any]
    ) -> None:
        await attention.flag(
            session, row, AttentionReason.NO_COURIER_FOUND.value, Actor.system(), now, meta
        )

    async def record(
        self,
        session: AsyncSession,
        row: Order,
        event: JobEvent,
        actor: Actor,
        meta: dict[str, Any],
    ) -> None:
        await state_machine.record_event(session, row, _EVENT_TYPES[event], actor, meta)

    async def assign(
        self,
        session: AsyncSession,
        row: Order,
        courier_id: uuid.UUID,
        actor: Actor,
        *,
        clear_attention: bool = False,
    ) -> Order:
        """One UPDATE; an order already ``ready_for_pickup`` moves to ``courier_assigned``."""

        def set_courier(o: Order) -> None:
            o.courier_id = courier_id
            o.dispatch_status = DispatchStatus.ASSIGNED
            o.courier_arrived_merchant_at = None
            if clear_attention:
                attention.clear_flag(o)

        return await self._change(session, row, OrderStatus.COURIER_ASSIGNED, actor, set_courier)

    async def unassign(self, session: AsyncSession, row: Order, actor: Actor) -> Order:
        """Back to ``searching``; ``courier_assigned`` moves back to ``ready_for_pickup``."""

        def unset_courier(o: Order) -> None:
            o.courier_id = None
            o.dispatch_status = DispatchStatus.SEARCHING
            o.courier_arrived_merchant_at = None
            attention.clear_flag(o)

        return await self._change(session, row, OrderStatus.READY_FOR_PICKUP, actor, unset_courier)

    async def _change(
        self,
        session: AsyncSession,
        row: Order,
        target: OrderStatus,
        actor: Actor,
        change: Callable[[Order], None],
    ) -> Order:
        """``change`` the order, moving it to ``target`` too when it is one step away."""
        moves_from = {
            OrderStatus.COURIER_ASSIGNED: OrderStatus.READY_FOR_PICKUP,
            OrderStatus.READY_FOR_PICKUP: OrderStatus.COURIER_ASSIGNED,
        }
        if row.status == moves_from[target]:
            return await state_machine.transition(
                session, row.id, target, actor, extra_changes=change
            )
        change(row)
        await orders_repository.save(session)
        return row


ORDER_JOBS: Final = OrderJobs()
