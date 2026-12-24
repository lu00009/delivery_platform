"""The assigned courier's side of a delivery: arrive, pick up, arrive, deliver, report issues.

Only the courier assigned to the order (``orders.courier_id``) reaches it;
for anyone else it is 404 ``ORDER_NOT_FOUND``, like a missing order. Every
step locks the order and moves it through ``state_machine.transition``:

- ``arrived_at_merchant``: while the merchant still has the order (``accepted``
  to ``courier_assigned``); records the time once and tells the merchant.
- ``picked_up``: only from ``ready_for_pickup`` / ``courier_assigned`` (409
  ``ORDER_NOT_READY`` while still being prepared). Issues the delivery code,
  then moves the order to ``picked_up`` and on to ``on_the_way``.
- ``arrived_at_customer``: while ``on_the_way``; records the time once.
- ``deliver``: ``on_the_way`` -> ``delivered`` only with the right code (SRS
  rule 15). A wrong code is counted and committed even though the request
  fails; the ``MAX_ATTEMPTS``-th locks the delivery (409
  ``DELIVERY_OTP_LOCKED``, the order is flagged for an admin), and every
  later try is refused, right code or not.
- ``report_issue``: stores a ``delivery_issues`` row and flags the order.

Picking up writes the order twice in one transaction (two status changes),
so it takes ``FOR KEY SHARE`` on the checkout group before the order lock:
see ``orders.repository.key_share_lock_group``. Every other step writes the
order once.
"""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.pagination import Page, PageParams
from app.modules.catalog.icons import order_item_icon
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.couriers.models import Courier
from app.modules.deliveries import otp, repository
from app.modules.deliveries.errors import (
    DeliveryOtpLocked,
    InvalidDeliveryOtp,
    InvalidDeliveryStep,
    OrderNotReady,
)
from app.modules.deliveries.models import DeliveryIssue
from app.modules.deliveries.otp import DeliveryOtpStore
from app.modules.deliveries.schemas import (
    CurrentDeliveryOut,
    DeliverIn,
    DeliveryHistoryOut,
    DeliveryItemOut,
    DeliveryMerchantOut,
    DeliveryOut,
    DeliveryStep,
    DropOffOut,
    IssueIn,
    IssueOut,
)
from app.modules.orders import attention, event_types, state_machine
from app.modules.orders import repository as orders_repository
from app.modules.orders.errors import OrderNotFound
from app.modules.orders.models import AttentionReason, Order, OrderStatus
from app.modules.uploads import service as uploads_service
from app.modules.uploads.models import UploadPurpose
from app.modules.users.models import User

S = OrderStatus
EVENT_COURIER_ARRIVED = event_types.COURIER_ARRIVED

# The order is still at the merchant's.
AT_MERCHANT_STATUSES = frozenset({S.ACCEPTED, S.PREPARING, S.READY_FOR_PICKUP, S.COURIER_ASSIGNED})
PICKUP_STATUSES = frozenset({S.READY_FOR_PICKUP, S.COURIER_ASSIGNED})
# The customer's phone is shown to the courier from pickup on.
PHONE_VISIBLE_STATUSES = frozenset({S.PICKED_UP, S.ON_THE_WAY})
# The customer sees the delivery code only while the order is on its way.
OTP_VISIBLE_STATUSES = frozenset({S.PICKED_UP, S.ON_THE_WAY})


async def my_courier(session: AsyncSession, user: User, *, for_update: bool = False) -> Courier:
    courier = await couriers_repository.get_by_user(session, user.id, for_update=for_update)
    if courier is None:
        raise CourierNotFound()
    return courier


async def _lock_assigned(
    session: AsyncSession, user: User, order_id: uuid.UUID
) -> tuple[Order, Courier]:
    """The order, locked, and its courier, if ``user`` is that courier; else 404."""
    courier = await my_courier(session, user)
    order = await orders_repository.lock_order(session, order_id)
    if order is None or order.courier_id != courier.id:
        raise OrderNotFound(details={"order_id": str(order_id)})
    return order, courier


def _require(order: Order, allowed: frozenset[OrderStatus]) -> None:
    if order.status not in allowed:
        raise InvalidDeliveryStep(details={"current_status": order.status.value})


async def delivery_out(session: AsyncSession, order_id: uuid.UUID) -> DeliveryOut:
    row = await repository.delivery_view(session, order_id)
    if row is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    order, merchant, shop_lat, shop_lng, drop_lat, drop_lng = row
    items = await orders_repository.items_of(session, order.id)
    return DeliveryOut(
        order_id=order.id,
        short_code=order.short_code,
        status=order.status,
        dispatch_status=order.dispatch_status,
        merchant=DeliveryMerchantOut(
            id=merchant.id,
            name=merchant.name,
            phone=merchant.phone,
            address_text=merchant.address_text,
            latitude=shop_lat,
            longitude=shop_lng,
        ),
        drop_off=DropOffOut(
            latitude=drop_lat,
            longitude=drop_lng,
            address_text=order.delivery_address_text,
            landmark=order.delivery_landmark,
            instructions=order.delivery_instructions,
        ),
        customer_phone=order.contact_phone if order.status in PHONE_VISIBLE_STATUSES else None,
        items=[
            DeliveryItemOut(
                product_name=item.product_name,
                icon_key=order_item_icon(item.icon_key, item.product_name),
                quantity=item.quantity,
                options=[str(option.get("name", "")) for option in item.options],
                note=item.note,
            )
            for item in items
        ],
        delivery_distance_m=order.delivery_distance_m,
        courier_earning_santim=order.courier_earning_santim,
        prep_minutes=order.merchant_prep_min,
        arrived_at_merchant_at=order.courier_arrived_merchant_at,
        arrived_at_customer_at=order.courier_arrived_customer_at,
        otp_attempts_left=max(otp.MAX_ATTEMPTS - order.delivery_otp_attempts, 0),
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


# The courier still has the order: from assignment until it is handed over.
ACTIVE_STATUSES = AT_MERCHANT_STATUSES | frozenset({S.PICKED_UP, S.ON_THE_WAY})


def current_step(order: Order) -> DeliveryStep:
    if order.status in AT_MERCHANT_STATUSES:
        if order.courier_arrived_merchant_at is None:
            return DeliveryStep.GO_TO_MERCHANT
        if order.status in PICKUP_STATUSES:
            return DeliveryStep.PICK_UP
        return DeliveryStep.WAIT_FOR_ORDER
    if order.delivery_otp_attempts >= otp.MAX_ATTEMPTS:
        return DeliveryStep.CONTACT_SUPPORT
    if order.courier_arrived_customer_at is None:
        return DeliveryStep.GO_TO_CUSTOMER
    return DeliveryStep.HAND_OVER


async def current_delivery(session: AsyncSession, user: User) -> CurrentDeliveryOut | None:
    """The courier's active order with its next step; None when they have none."""
    courier = await my_courier(session, user)
    order_id = await repository.active_order_id_of_courier(session, courier.id, ACTIVE_STATUSES)
    if order_id is None:
        return None
    out = await delivery_out(session, order_id)
    order = await orders_repository.get_order(session, order_id)
    if order is None:  # rows are never deleted
        return None
    return CurrentDeliveryOut(**out.model_dump(), current_step=current_step(order))


async def delivery_history(
    session: AsyncSession, user: User, page: PageParams
) -> Page[DeliveryHistoryOut]:
    """The courier's delivered orders, newest first."""
    courier = await my_courier(session, user)
    rows = await repository.delivered_orders_of_courier(
        session, courier.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build(
        [
            DeliveryHistoryOut(
                order_id=order.id,
                short_code=order.short_code,
                merchant_name=merchant_name,
                drop_off_address_text=order.delivery_address_text,
                delivery_distance_m=order.delivery_distance_m,
                courier_earning_santim=order.courier_earning_santim,
                delivered_at=delivered_at,
            )
            for order, merchant_name, delivered_at in rows
        ]
    )


async def customer_otp(store: DeliveryOtpStore, order: Order) -> str | None:
    """The plain delivery code for the customer's order detail, while the order is on its way."""
    if order.status not in OTP_VISIBLE_STATUSES:
        return None
    return await store.get(order.id)


# ---------------------------------------------------------------------------
# Steps


async def arrived_at_merchant(
    session: AsyncSession, user: User, order_id: uuid.UUID, now: datetime
) -> DeliveryOut:
    order, _ = await _lock_assigned(session, user, order_id)
    _require(order, AT_MERCHANT_STATUSES)
    if order.courier_arrived_merchant_at is None:
        order.courier_arrived_merchant_at = now
        await orders_repository.save(session)
        await state_machine.record_event(
            session,
            order,
            EVENT_COURIER_ARRIVED,
            state_machine.Actor.from_user(user),
            {"at": "merchant"},
        )
    return await delivery_out(session, order_id)


async def picked_up(
    session: AsyncSession,
    settings: Settings,
    store: DeliveryOtpStore,
    user: User,
    order_id: uuid.UUID,
) -> DeliveryOut:
    """``ready_for_pickup`` / ``courier_assigned`` -> ``picked_up`` -> ``on_the_way``."""
    courier = await my_courier(session, user)
    unlocked = await orders_repository.get_order(session, order_id)
    if unlocked is None or unlocked.courier_id != courier.id:
        raise OrderNotFound(details={"order_id": str(order_id)})
    await orders_repository.key_share_lock_group(session, unlocked.checkout_group_id)
    order, _ = await _lock_assigned(session, user, order_id)
    if order.status in {S.ACCEPTED, S.PREPARING}:
        raise OrderNotReady(details={"current_status": order.status.value})
    _require(order, PICKUP_STATUSES)

    code = otp.generate_code()
    code_hash = otp.hash_code(settings, order.id, code)

    def issue_code(o: Order) -> None:
        o.delivery_otp_hash = code_hash
        o.delivery_otp_attempts = 0

    # Saved first: if Redis fails, nothing is committed and the courier tries again.
    await store.save(order.id, code)
    actor = state_machine.Actor.from_user(user)
    await state_machine.transition(session, order.id, S.PICKED_UP, actor, extra_changes=issue_code)
    await state_machine.transition(session, order.id, S.ON_THE_WAY, actor)
    return await delivery_out(session, order_id)


async def arrived_at_customer(
    session: AsyncSession, user: User, order_id: uuid.UUID, now: datetime
) -> DeliveryOut:
    order, _ = await _lock_assigned(session, user, order_id)
    _require(order, frozenset({S.ON_THE_WAY}))
    if order.courier_arrived_customer_at is None:
        order.courier_arrived_customer_at = now
        await orders_repository.save(session)
        await state_machine.record_event(
            session,
            order,
            EVENT_COURIER_ARRIVED,
            state_machine.Actor.from_user(user),
            {"at": "customer"},
        )
    return await delivery_out(session, order_id)


async def deliver(
    session: AsyncSession,
    settings: Settings,
    user: User,
    order_id: uuid.UUID,
    data: DeliverIn,
    now: datetime,
) -> DeliveryOut:
    """``on_the_way`` -> ``delivered`` with the customer's code.

    A wrong code is committed here, before the error is raised: the request's
    rollback must not undo the count.
    """
    order, _ = await _lock_assigned(session, user, order_id)
    _require(order, frozenset({S.ON_THE_WAY}))
    if order.delivery_otp_attempts >= otp.MAX_ATTEMPTS:
        raise DeliveryOtpLocked()

    actor = state_machine.Actor.from_user(user)
    if otp.verify(settings, order.id, data.otp, order.delivery_otp_hash):
        await state_machine.transition(session, order.id, S.DELIVERED, actor)
        return await delivery_out(session, order_id)

    attempts = order.delivery_otp_attempts + 1
    order.delivery_otp_attempts = attempts
    locked = attempts >= otp.MAX_ATTEMPTS
    if locked:
        await attention.flag(session, order, AttentionReason.DELIVERY_OTP_LOCKED.value, actor, now)
    else:
        await orders_repository.save(session)
    await session.commit()
    if locked:
        raise DeliveryOtpLocked()
    raise InvalidDeliveryOtp(details={"attempts_left": otp.MAX_ATTEMPTS - attempts})


async def report_issue(
    session: AsyncSession, user: User, order_id: uuid.UUID, data: IssueIn, now: datetime
) -> IssueOut:
    order, courier = await _lock_assigned(session, user, order_id)
    _require(order, frozenset(s for s in OrderStatus if s not in state_machine.FINAL_STATUSES))
    if data.photo_key is not None:
        await uploads_service.require_confirmed(
            session, user, data.photo_key, UploadPurpose.DELIVERY_ISSUE_PHOTO
        )
    issue = await repository.add_issue(
        session,
        DeliveryIssue(
            order_id=order.id,
            courier_id=courier.id,
            type=data.type,
            note=data.note,
            photo_key=data.photo_key,
        ),
    )
    await attention.flag(
        session,
        order,
        data.type.value,
        state_machine.Actor.from_user(user),
        now,
        {"issue_id": str(issue.id)},
    )
    return IssueOut(
        id=issue.id,
        order_id=issue.order_id,
        type=issue.type,
        note=issue.note,
        photo_key=issue.photo_key,
        created_at=issue.created_at,
    )
