import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.addresses.models import WGS84_SRID
from app.modules.cart.models import NOTE_MAX_LENGTH
from app.modules.catalog.icons import IconKey
from app.modules.catalog.models import ICON_KEY_TYPE, PRODUCT_NAME_MAX_LENGTH
from app.modules.users.models import E164_PATTERN

SHORT_CODE_MAX_LENGTH = 16
CANCEL_REASON_MAX_LENGTH = 500
ATTENTION_REASON_MAX_LENGTH = 64


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class PaymentMethod(StrEnum):
    """Digital payment methods only: there is no cash on delivery."""

    TELEBIRR = "telebirr"
    CBE_BIRR = "cbe_birr"
    CHAPA = "chapa"


class CheckoutGroupStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    # The payment succeeded and at least one order was confirmed.
    PAID = "paid"
    # The payment failed or timed out; the orders were cancelled.
    CANCELLED = "cancelled"


class OrderStatus(StrEnum):
    """The merchant- and customer-facing lifecycle (SRS 4.2).

    Only ``app.modules.orders.state_machine`` changes it; see the transition
    table there. ``delivered``, ``cancelled``, ``rejected`` and ``failed`` are
    final.
    """

    PENDING_PAYMENT = "pending_payment"
    PAYMENT_CONFIRMED = "payment_confirmed"
    ACCEPTED = "accepted"
    PREPARING = "preparing"
    READY_FOR_PICKUP = "ready_for_pickup"
    COURIER_ASSIGNED = "courier_assigned"
    PICKED_UP = "picked_up"
    ON_THE_WAY = "on_the_way"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    FAILED = "failed"


class DispatchStatus(StrEnum):
    """The courier search, which runs alongside the merchant's preparation.

    A courier may be assigned (``assigned``, with ``orders.courier_id`` set)
    while the order is still ``accepted`` or ``preparing``; ``order.status``
    becomes ``courier_assigned`` only when the courier is assigned after the
    order is ``ready_for_pickup``. The dispatch module owns these values.
    """

    NOT_STARTED = "not_started"
    SEARCHING = "searching"
    ASSIGNED = "assigned"


class AttentionReason(StrEnum):
    """Why an order was flagged ``needs_attention`` for an admin (the latest reason wins).

    A courier's delivery issue is flagged with the issue's type
    (``app.modules.deliveries.models.DeliveryIssueType``) instead.
    """

    # Dispatch found no courier within 15 minutes; it keeps searching.
    NO_COURIER_FOUND = "NO_COURIER_FOUND"
    # The courier entered a wrong delivery code too often.
    DELIVERY_OTP_LOCKED = "DELIVERY_OTP_LOCKED"
    # Money arrived for a payment we had closed (or with the wrong amount):
    # the orders were refunded, not revived; check the provider's dashboard.
    PAYMENT_MISMATCH = "PAYMENT_MISMATCH"


class SettlementChoice(StrEnum):
    """Where the money of an order cancelled or failed with less than a full refund goes.

    ``retain_platform``: the platform keeps what was not refunded.
    ``compensate_merchant``: the merchant earns subtotal minus commission, the
    courier its fee if the order was picked up, the platform the rest (it
    funds any shortfall).
    """

    RETAIN_PLATFORM = "retain_platform"
    COMPENSATE_MERCHANT = "compensate_merchant"


class ActorRole(StrEnum):
    """Who changed an order's status. Merchant owners and staff are both ``merchant``."""

    CUSTOMER = "customer"
    MERCHANT = "merchant"
    COURIER = "courier"
    ADMIN = "admin"
    # The platform itself: payment callbacks, timeouts, dispatch.
    SYSTEM = "system"


class CheckoutGroup(IdTimestampMixin, Base):
    """One checkout: the orders (one per merchant) a customer placed and pays for together.

    ``total_santim`` is the sum of the orders' totals: what the customer pays.
    A promo code applies to the whole group; ``discount_santim`` is the sum of
    the orders' discounts.
    """

    __tablename__ = "checkout_groups"
    __table_args__ = (
        CheckConstraint("total_santim >= 0", name="total_santim_non_negative"),
        CheckConstraint("discount_santim >= 0", name="discount_santim_non_negative"),
        Index("ix_checkout_groups_customer_id", "customer_id"),
        # Promo usage counts.
        Index("ix_checkout_groups_promo_code_id_customer_id", "promo_code_id", "customer_id"),
    )

    # RESTRICT: orders and their money never disappear with a user.
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[CheckoutGroupStatus] = mapped_column(
        _pg_enum(CheckoutGroupStatus, "checkout_group_status")
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(_pg_enum(PaymentMethod, "payment_method"))
    total_santim: Mapped[int] = mapped_column(BigInteger)
    promo_code_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("promo_codes.id", ondelete="RESTRICT")
    )
    discount_santim: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")


class Order(IdTimestampMixin, Base):
    """One merchant's part of a checkout.

    Everything needed to fulfil, pay out and display the order is copied here
    when it is placed (address, prices, fees, commission), so the order never
    depends on rows that may change later. ``total_santim`` is
    ``subtotal + delivery_fee + service_fee - discount``. The platform funds the
    discount: ``commission_santim`` is computed on the full subtotal.

    ``version`` is an optimistic lock: every ORM update checks and increments
    it, so two actors changing the same order cannot overwrite each other.
    """

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(f"contact_phone ~ '{E164_PATTERN}'", name="contact_phone_e164"),
        CheckConstraint("subtotal_santim > 0", name="subtotal_santim_positive"),
        CheckConstraint("delivery_fee_santim >= 0", name="delivery_fee_santim_non_negative"),
        CheckConstraint("service_fee_santim >= 0", name="service_fee_santim_non_negative"),
        CheckConstraint(
            "discount_santim BETWEEN 0 AND subtotal_santim", name="discount_santim_range"
        ),
        CheckConstraint(
            "total_santim = subtotal_santim + delivery_fee_santim + service_fee_santim "
            "- discount_santim",
            name="total_santim_sum",
        ),
        CheckConstraint("commission_santim >= 0", name="commission_santim_non_negative"),
        CheckConstraint("courier_earning_santim >= 0", name="courier_earning_santim_non_negative"),
        CheckConstraint("delivery_distance_m >= 0", name="delivery_distance_m_non_negative"),
        CheckConstraint("merchant_prep_min >= 1", name="merchant_prep_min_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("delivery_otp_attempts >= 0", name="delivery_otp_attempts_non_negative"),
        CheckConstraint(
            "needs_attention = (needs_attention_at IS NOT NULL)",
            name="needs_attention_at_when_flagged",
        ),
        Index("ix_orders_checkout_group_id", "checkout_group_id"),
        Index("ix_orders_customer_id_created_at", "customer_id", "created_at"),
        Index("ix_orders_merchant_id_status", "merchant_id", "status"),
        Index("ix_orders_courier_id", "courier_id"),
        # The dispatch sweep's queue.
        Index(
            "ix_orders_dispatch_searching",
            "id",
            postgresql_where="dispatch_status = 'searching'",
        ),
        # The admin's queue of flagged orders.
        Index(
            "ix_orders_needs_attention_at",
            "needs_attention_at",
            postgresql_where="needs_attention",
        ),
    )

    checkout_group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("checkout_groups.id", ondelete="RESTRICT")
    )
    # Human-readable, e.g. "AD-7K3Q9": what customers, merchants and couriers read out.
    short_code: Mapped[str] = mapped_column(String(SHORT_CODE_MAX_LENGTH), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="RESTRICT"))
    courier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("couriers.id", ondelete="RESTRICT")
    )
    # Set only by app.modules.orders.state_machine; new orders start at pending_payment.
    status: Mapped[OrderStatus] = mapped_column(
        _pg_enum(OrderStatus, "order_status"), default=OrderStatus.PENDING_PAYMENT
    )
    dispatch_status: Mapped[DispatchStatus] = mapped_column(
        _pg_enum(DispatchStatus, "dispatch_status"),
        default=DispatchStatus.NOT_STARTED,
        server_default=DispatchStatus.NOT_STARTED.value,
    )

    # Delivery address, copied from the customer's saved address.
    delivery_location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    delivery_address_text: Mapped[str] = mapped_column(String(500))
    delivery_landmark: Mapped[str | None] = mapped_column(String(200))
    delivery_instructions: Mapped[str | None] = mapped_column(String(500))
    contact_phone: Mapped[str] = mapped_column(String(16))
    # Road distance merchant to drop-off the delivery fee was priced on, metres.
    delivery_distance_m: Mapped[int] = mapped_column(Integer)

    # Integer santim (1 ETB = 100 santim).
    subtotal_santim: Mapped[int] = mapped_column(BigInteger)
    delivery_fee_santim: Mapped[int] = mapped_column(BigInteger)
    service_fee_santim: Mapped[int] = mapped_column(BigInteger)
    discount_santim: Mapped[int] = mapped_column(BigInteger)
    total_santim: Mapped[int] = mapped_column(BigInteger)
    commission_santim: Mapped[int] = mapped_column(BigInteger)
    courier_earning_santim: Mapped[int] = mapped_column(BigInteger)
    # The platform_settings version the order was priced with.
    settings_version: Mapped[int] = mapped_column(Integer)
    merchant_prep_min: Mapped[int] = mapped_column(SmallInteger)
    # HMAC of the 4-digit delivery code, set when the courier picks the order up.
    delivery_otp_hash: Mapped[str | None] = mapped_column(String(255))
    # Wrong delivery codes entered; at DELIVERY_OTP_MAX_ATTEMPTS the courier must call support.
    delivery_otp_attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    courier_arrived_merchant_at: Mapped[datetime | None]
    courier_arrived_customer_at: Mapped[datetime | None]
    # Flagged for an admin: no courier found, a delivery issue, a locked delivery code.
    # Never cleared automatically; an admin reassigning the courier clears it.
    needs_attention: Mapped[bool] = mapped_column(default=False, server_default="false")
    needs_attention_reason: Mapped[str | None] = mapped_column(String(ATTENTION_REASON_MAX_LENGTH))
    needs_attention_at: Mapped[datetime | None]
    # When the order's tracked stock was put back (cancel, reject, fail, timeout).
    # Set once: restoring is idempotent (payments.repository.restore_stock).
    stock_restored_at: Mapped[datetime | None]
    # An admin's settlement of money not refunded on cancel/fail (SettlementChoice).
    settlement: Mapped[str | None] = mapped_column(String(32))
    settlement_reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
    # The reason given for the move to cancelled, rejected or failed.
    cancel_reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    # Replaces IdTimestampMixin's mapper args, so eager_defaults is repeated.
    __mapper_args__: ClassVar[dict[str, Any]] = {  # type: ignore[misc]
        "eager_defaults": True,
        "version_id_col": version,
    }


class OrderItem(IdTimestampMixin, Base):
    """A line of an order, copied from the cart and catalog when the order is placed.

    ``product_id`` is kept for reporting only and becomes null if the product
    is deleted; nothing about the order is read from the product row.
    ``options`` is a list of ``{"option_id", "group_name", "name",
    "price_delta_santim"}``. ``unit_price_santim`` is the product price plus
    the option deltas.
    """

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint("unit_price_santim > 0", name="unit_price_santim_positive"),
        CheckConstraint(
            "line_total_santim = unit_price_santim * quantity", name="line_total_santim_product"
        ),
        Index("ix_order_items_order_id", "order_id"),
        Index("ix_order_items_product_id", "product_id"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL")
    )
    product_name: Mapped[str] = mapped_column(String(PRODUCT_NAME_MAX_LENGTH))
    # The resolved icon at checkout. Null on lines placed before icons existed.
    icon_key: Mapped[IconKey | None] = mapped_column(ICON_KEY_TYPE)
    unit_price_santim: Mapped[int] = mapped_column(BigInteger)
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    quantity: Mapped[int] = mapped_column(SmallInteger)
    line_total_santim: Mapped[int] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))


class OrderStatusHistory(IdTimestampMixin, Base):
    """One row per status change, written by the state machine in the same transaction.

    The row for the order's creation has ``from_status`` null. Rows are only
    ever inserted; ``actor_user_id`` is null when the platform acted (``system``).
    """

    __tablename__ = "order_status_history"
    __table_args__ = (
        CheckConstraint(
            "(actor_role = 'system') = (actor_user_id IS NULL)", name="actor_user_matches_role"
        ),
        Index("ix_order_status_history_order_id_created_at", "order_id", "created_at"),
        Index("ix_order_status_history_actor_user_id", "actor_user_id"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    from_status: Mapped[OrderStatus | None] = mapped_column(_pg_enum(OrderStatus, "order_status"))
    to_status: Mapped[OrderStatus] = mapped_column(_pg_enum(OrderStatus, "order_status"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    actor_role: Mapped[ActorRole] = mapped_column(_pg_enum(ActorRole, "order_actor_role"))
    reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class OrderEvent(IdTimestampMixin, Base):
    """Transactional outbox: domain events about orders, waiting to be published.

    Written in the same transaction as the change they describe;
    ``app.modules.orders.outbox`` publishes them to Redis and then sets
    ``processed_at``. Publishing is at-least-once: consumers dedupe on
    ``payload["event_id"]``.
    """

    __tablename__ = "order_events"
    __table_args__ = (
        Index("ix_order_events_order_id", "order_id"),
        # The relay's queue: only unprocessed rows, in id (time) order.
        Index(
            "ix_order_events_unprocessed",
            "id",
            postgresql_where="processed_at IS NULL",
        ),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    event_type: Mapped[str] = mapped_column(String(64))  # e.g. "order.status_changed"
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    processed_at: Mapped[datetime | None]
