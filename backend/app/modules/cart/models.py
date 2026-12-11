import uuid
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

MAX_ITEM_QUANTITY = 50
NOTE_MAX_LENGTH = 200
ACTIVE_CART_PREDICATE = "status = 'active'"


class CartStatus(StrEnum):
    ACTIVE = "active"
    # Set by checkout (a later task); a checked-out cart is never changed again.
    CHECKED_OUT = "checked_out"


class Cart(IdTimestampMixin, Base):
    """A customer's cart. At most one ``active`` cart per user.

    A cart may hold items from several merchants; the service caps how many.
    """

    __tablename__ = "carts"
    __table_args__ = (
        # One active cart per user; checked-out carts are not in the index.
        Index(
            "uq_carts_user_id_active",
            "user_id",
            unique=True,
            postgresql_where=text(ACTIVE_CART_PREDICATE),
        ),
        Index("ix_carts_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[CartStatus] = mapped_column(
        Enum(
            CartStatus,
            name="cart_status",
            values_callable=lambda members: [m.value for m in members],
        ),
        default=CartStatus.ACTIVE,
        server_default=CartStatus.ACTIVE.value,
    )


class CartItem(IdTimestampMixin, Base):
    """One line of a cart: a product with its chosen options.

    ``unit_price_snapshot_santim`` is the unit price (product price plus option
    deltas) the server computed when the line was added or last changed; the
    cart compares it with the current price to report ``PRICE_CHANGED``.
    ``option_ids`` is kept sorted, so two lines with the same choices compare
    equal. Deleting a product deletes its cart lines.
    """

    __tablename__ = "cart_items"
    __table_args__ = (
        CheckConstraint(f"quantity BETWEEN 1 AND {MAX_ITEM_QUANTITY}", name="quantity_range"),
        CheckConstraint("unit_price_snapshot_santim > 0", name="unit_price_positive"),
        CheckConstraint(f"char_length(note) <= {NOTE_MAX_LENGTH}", name="note_length"),
        Index("ix_cart_items_cart_id_merchant_id", "cart_id", "merchant_id"),
        Index("ix_cart_items_product_id", "product_id"),
        Index("ix_cart_items_merchant_id", "merchant_id"),
    )

    cart_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    quantity: Mapped[int] = mapped_column(SmallInteger)
    option_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid()), default=list, server_default=text("'{}'")
    )
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))
    # Integer santim (1 ETB = 100 santim).
    unit_price_snapshot_santim: Mapped[int] = mapped_column(BigInteger)
