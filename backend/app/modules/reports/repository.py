"""Report queries. Every one is read-only and filters on an indexed timestamp.

``start`` is inclusive and ``end`` exclusive (UTC instants of local midnights).
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Date,
    Row,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modules.couriers.models import Courier
from app.modules.dispatch.models import DeliveryOffer, OfferStatus
from app.modules.ledger.models import PLATFORM_ACCOUNT, LedgerEntry, LedgerEntryType
from app.modules.merchants.models import Merchant
from app.modules.orders.models import ActorRole, Order, OrderStatus, OrderStatusHistory
from app.modules.parcels.models import ParcelOrder, ParcelStatus, ParcelStatusHistory
from app.modules.payouts.models import PayoutPartyType
from app.modules.reports.models import ReportExport

# A result row of any width: Row is variadic over its column types.
AnyRow = Row[*tuple[Any, ...]]

LOCAL_TIMEZONE_NAME = "Africa/Addis_Ababa"
ENDED_STATUSES = (OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.FAILED)
EARNED_TYPES = (
    LedgerEntryType.ORDER_PAYMENT,
    LedgerEntryType.COMMISSION,
    LedgerEntryType.COURIER_FEE,
)


def _paid() -> ColumnElement[bool]:
    """The order's payment succeeded at some point (it reached payment_confirmed).

    An alias, so the subquery correlates only ``Order`` even in a query that
    also joins the history (the cancellations report).
    """
    history = aliased(OrderStatusHistory)
    return exists().where(
        history.order_id == Order.id,
        history.to_status == OrderStatus.PAYMENT_CONFIRMED,
    )


def _in_range(column: Any, start: datetime, end: datetime) -> ColumnElement[bool]:
    return and_(column >= start, column < end)


def _sum_if(condition: ColumnElement[bool], column: Any) -> Any:
    return func.coalesce(func.sum(case((condition, column), else_=0)), 0)


def _count_if(condition: ColumnElement[bool]) -> Any:
    return func.count().filter(condition)


_DELIVERED = Order.status == OrderStatus.DELIVERED


async def sales(
    session: AsyncSession, start: datetime, end: datetime, granularity: str
) -> Sequence[AnyRow]:
    """Per bucket (local date of its first day): order counts and delivered money."""
    local = func.timezone(LOCAL_TIMEZONE_NAME, Order.created_at)
    bucket = cast(func.date_trunc(granularity, local), Date).label("period_start")
    paid = _paid()
    result = await session.execute(
        select(
            bucket,
            _count_if(paid).label("paid_orders"),
            _count_if(_DELIVERED).label("delivered_orders"),
            _count_if(and_(paid, Order.status.in_(ENDED_STATUSES))).label("cancelled_orders"),
            _sum_if(_DELIVERED, Order.subtotal_santim).label("gmv_santim"),
            _sum_if(_DELIVERED, Order.delivery_fee_santim).label("delivery_fee_santim"),
            _sum_if(_DELIVERED, Order.service_fee_santim).label("service_fee_santim"),
            _sum_if(_DELIVERED, Order.discount_santim).label("discount_santim"),
            _sum_if(_DELIVERED, Order.total_santim).label("total_santim"),
            _sum_if(_DELIVERED, Order.commission_santim).label("commission_santim"),
            _sum_if(_DELIVERED, Order.courier_earning_santim).label("courier_earning_santim"),
        )
        .where(_in_range(Order.created_at, start, end))
        .group_by(bucket)
        .order_by(bucket)
    )
    return result.all()


_SETTLED_PARCEL = ParcelOrder.status.in_((ParcelStatus.DELIVERED, ParcelStatus.RETURNED))


async def parcels(
    session: AsyncSession, start: datetime, end: datetime, granularity: str
) -> Sequence[AnyRow]:
    """Per bucket (local date of its first day) of creation: parcel counts and money."""
    local = func.timezone(LOCAL_TIMEZONE_NAME, ParcelOrder.created_at)
    bucket = cast(func.date_trunc(granularity, local), Date).label("period_start")
    history = aliased(ParcelStatusHistory)
    paid = exists().where(
        history.parcel_id == ParcelOrder.id,
        history.to_status == ParcelStatus.SEARCHING_COURIER,
    )
    status = ParcelOrder.status
    result = await session.execute(
        select(
            bucket,
            _count_if(paid).label("paid_parcels"),
            _count_if(status == ParcelStatus.DELIVERED).label("delivered_parcels"),
            _count_if(status == ParcelStatus.RETURNED).label("returned_parcels"),
            _count_if(and_(paid, status == ParcelStatus.CANCELLED)).label("cancelled_parcels"),
            _count_if(status == ParcelStatus.REFUSED_AT_PICKUP).label("refused_parcels"),
            _count_if(and_(paid, status == ParcelStatus.FAILED)).label("failed_parcels"),
            _sum_if(_SETTLED_PARCEL, ParcelOrder.total_santim).label("revenue_santim"),
            _sum_if(_SETTLED_PARCEL, ParcelOrder.commission_santim).label("commission_santim"),
            _sum_if(_SETTLED_PARCEL, ParcelOrder.courier_earning_santim).label(
                "courier_earning_santim"
            ),
            func.coalesce(func.sum(ParcelOrder.cancellation_fee_santim), 0).label(
                "cancellation_fee_santim"
            ),
        )
        .where(_in_range(ParcelOrder.created_at, start, end))
        .group_by(bucket)
        .order_by(bucket)
    )
    return result.all()


async def merchants(session: AsyncSession, start: datetime, end: datetime) -> Sequence[AnyRow]:
    paid = _paid()
    gmv = _sum_if(_DELIVERED, Order.subtotal_santim)
    result = await session.execute(
        select(
            Merchant.id.label("merchant_id"),
            Merchant.name.label("merchant_name"),
            _count_if(paid).label("paid_orders"),
            _count_if(_DELIVERED).label("delivered_orders"),
            _count_if(Order.status == OrderStatus.REJECTED).label("rejected_orders"),
            _count_if(and_(paid, Order.status == OrderStatus.CANCELLED)).label("cancelled_orders"),
            _count_if(Order.status == OrderStatus.FAILED).label("failed_orders"),
            gmv.label("gmv_santim"),
            _sum_if(_DELIVERED, Order.commission_santim).label("commission_santim"),
            _sum_if(_DELIVERED, Order.total_santim).label("delivered_total_santim"),
        )
        .join(Merchant, Merchant.id == Order.merchant_id)
        .where(_in_range(Order.created_at, start, end), paid)
        .group_by(Merchant.id, Merchant.name)
        .order_by(gmv.desc(), Merchant.id)
    )
    return result.all()


def _first_reached(status: OrderStatus) -> Any:
    return (
        select(func.min(OrderStatusHistory.created_at))
        .where(OrderStatusHistory.order_id == Order.id, OrderStatusHistory.to_status == status)
        .correlate(Order)
        .scalar_subquery()
    )


async def courier_deliveries(
    session: AsyncSession, start: datetime, end: datetime
) -> Sequence[AnyRow]:
    """Per courier, orders placed in the range that they carried."""
    minutes = func.extract(
        "epoch", _first_reached(OrderStatus.DELIVERED) - _first_reached(OrderStatus.PICKED_UP)
    ) / literal(60)
    result = await session.execute(
        select(
            Order.courier_id,
            _count_if(_DELIVERED).label("delivered_orders"),
            _count_if(Order.status == OrderStatus.FAILED).label("failed_orders"),
            _sum_if(_DELIVERED, Order.courier_earning_santim).label("earnings_santim"),
            func.avg(case((_DELIVERED, minutes))).label("average_delivery_minutes"),
        )
        .where(_in_range(Order.created_at, start, end), Order.courier_id.is_not(None))
        .group_by(Order.courier_id)
    )
    return result.all()


async def courier_offers(session: AsyncSession, start: datetime, end: datetime) -> Sequence[AnyRow]:
    result = await session.execute(
        select(
            DeliveryOffer.courier_id,
            func.count().label("offers"),
            _count_if(DeliveryOffer.status == OfferStatus.ACCEPTED).label("offers_accepted"),
            _count_if(DeliveryOffer.status == OfferStatus.DECLINED).label("offers_declined"),
            _count_if(DeliveryOffer.status == OfferStatus.EXPIRED).label("offers_expired"),
        )
        .where(_in_range(DeliveryOffer.created_at, start, end))
        .group_by(DeliveryOffer.courier_id)
    )
    return result.all()


async def courier_names(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    result = await session.execute(select(Courier.id, Courier.full_name).where(Courier.id.in_(ids)))
    return {courier_id: name for courier_id, name in result}


async def merchant_names(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    result = await session.execute(select(Merchant.id, Merchant.name).where(Merchant.id.in_(ids)))
    return {merchant_id: name for merchant_id, name in result}


async def cancellations(
    session: AsyncSession, start: datetime, end: datetime
) -> Sequence[Row[OrderStatus, ActorRole, str | None, bool, int, int]]:
    """Ended orders placed in the range, by final status, who ended them, reason and payment.

    The final history row is the one that moved the order to its current
    status (a final status has no way out).
    """
    paid = _paid().label("paid")
    result = await session.execute(
        select(
            Order.status,
            OrderStatusHistory.actor_role,
            OrderStatusHistory.reason,
            paid,
            func.count(func.distinct(Order.id)).label("orders"),
            func.coalesce(func.sum(Order.total_santim), 0).label("total_santim"),
        )
        .join(
            OrderStatusHistory,
            and_(
                OrderStatusHistory.order_id == Order.id,
                OrderStatusHistory.to_status == Order.status,
            ),
        )
        .where(_in_range(Order.created_at, start, end), Order.status.in_(ENDED_STATUSES))
        .group_by(Order.status, OrderStatusHistory.actor_role, OrderStatusHistory.reason, paid)
    )
    return result.all()


async def commission(
    session: AsyncSession, start: datetime, end: datetime
) -> Sequence[Row[uuid.UUID, str, int, int, int]]:
    """The platform's commission entries booked in the range, per merchant."""
    amount = func.sum(LedgerEntry.amount_santim)
    result = await session.execute(
        select(
            Merchant.id.label("merchant_id"),
            Merchant.name.label("merchant_name"),
            func.count(func.distinct(Order.id)).label("orders"),
            func.coalesce(func.sum(Order.subtotal_santim), 0).label("gmv_santim"),
            func.coalesce(amount, 0).label("commission_santim"),
        )
        .join(Order, Order.id == LedgerEntry.order_id)
        .join(Merchant, Merchant.id == Order.merchant_id)
        .where(
            LedgerEntry.account == PLATFORM_ACCOUNT,
            LedgerEntry.entry_type == LedgerEntryType.COMMISSION,
            _in_range(LedgerEntry.created_at, start, end),
        )
        .group_by(Merchant.id, Merchant.name)
        .order_by(amount.desc(), Merchant.id)
    )
    return result.all()


async def settlement(
    session: AsyncSession, party_type: PayoutPartyType, start: datetime, end: datetime
) -> Sequence[AnyRow]:
    """Per account of the party type with any balance or movement by ``end``."""
    in_range = _in_range(LedgerEntry.created_at, start, end)
    opening = _sum_if(LedgerEntry.created_at < start, LedgerEntry.amount_santim)
    closing = func.coalesce(func.sum(LedgerEntry.amount_santim), 0)
    moved = _count_if(in_range)
    result = await session.execute(
        select(
            LedgerEntry.account,
            opening.label("opening_balance_santim"),
            _sum_if(
                and_(in_range, LedgerEntry.entry_type.in_(EARNED_TYPES)),
                LedgerEntry.amount_santim,
            ).label("earned_santim"),
            _sum_if(
                and_(in_range, LedgerEntry.entry_type == LedgerEntryType.REFUND),
                LedgerEntry.amount_santim,
            ).label("refunds_santim"),
            _sum_if(
                and_(in_range, LedgerEntry.entry_type == LedgerEntryType.ADJUSTMENT),
                LedgerEntry.amount_santim,
            ).label("adjustments_santim"),
            _sum_if(
                and_(in_range, LedgerEntry.entry_type == LedgerEntryType.PAYOUT),
                LedgerEntry.amount_santim,
            ).label("payouts_santim"),
            closing.label("closing_balance_santim"),
        )
        .where(
            LedgerEntry.account.startswith(f"{party_type.value}:", autoescape=True),
            LedgerEntry.created_at < end,
            # Money set aside for a payout is still owed until the payout is paid.
            LedgerEntry.entry_type != LedgerEntryType.PAYOUT_RESERVE,
        )
        .group_by(LedgerEntry.account)
        .having((closing != 0) | (opening != 0) | (moved > 0))
        .order_by(closing.desc(), LedgerEntry.account)
    )
    return result.all()


# ---------------------------------------------------------------------------
# Exports


async def add_export(session: AsyncSession, export: ReportExport) -> ReportExport:
    session.add(export)
    await session.flush()
    return export


async def get_export(session: AsyncSession, export_id: uuid.UUID) -> ReportExport | None:
    return await session.get(ReportExport, export_id, populate_existing=True)


async def lock_export(session: AsyncSession, export_id: uuid.UUID) -> ReportExport | None:
    export: ReportExport | None = await session.scalar(
        select(ReportExport)
        .where(ReportExport.id == export_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return export


async def list_exports(
    session: AsyncSession, requested_by: uuid.UUID, *, limit: int, offset: int
) -> list[ReportExport]:
    result = await session.scalars(
        select(ReportExport)
        .where(ReportExport.requested_by == requested_by)
        .order_by(ReportExport.created_at.desc(), ReportExport.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def save(session: AsyncSession) -> None:
    await session.flush()
