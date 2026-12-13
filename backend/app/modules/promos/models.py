from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, Enum, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

CODE_MIN_LENGTH = 3
CODE_MAX_LENGTH = 32
# Stored upper case: letters, digits, "-" and "_".
CODE_PATTERN = r"^[A-Z0-9_-]+$"
MAX_PERCENT_BPS = 10_000  # 100 %
MAX_DISCOUNT_SANTIM = 10_000_000  # 100,000 ETB


class DiscountType(StrEnum):
    PERCENT = "percent"  # discount_value in basis points of the subtotal (1000 = 10 %)
    FIXED = "fixed"  # discount_value in santim


class PromoCode(IdTimestampMixin, Base):
    """A discount code customers enter at checkout. The platform funds the discount.

    The discount applies to the item subtotal of the whole checkout (all
    merchants) and is split across its orders in proportion to their subtotals.
    A redemption is a checkout group that uses the code and is not cancelled.
    """

    __tablename__ = "promo_codes"
    __table_args__ = (
        CheckConstraint(f"code ~ '{CODE_PATTERN}'", name="code_format"),
        CheckConstraint(
            f"char_length(code) BETWEEN {CODE_MIN_LENGTH} AND {CODE_MAX_LENGTH}",
            name="code_length",
        ),
        CheckConstraint(
            f"(discount_type = 'percent' AND discount_value BETWEEN 1 AND {MAX_PERCENT_BPS}) OR "
            f"(discount_type = 'fixed' AND discount_value BETWEEN 1 AND {MAX_DISCOUNT_SANTIM})",
            name="discount_value_range",
        ),
        CheckConstraint(
            f"max_discount_santim IS NULL OR max_discount_santim BETWEEN 1 AND "
            f"{MAX_DISCOUNT_SANTIM}",
            name="max_discount_santim_range",
        ),
        CheckConstraint("min_subtotal_santim >= 0", name="min_subtotal_santim_non_negative"),
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="valid_window"),
        CheckConstraint("usage_limit IS NULL OR usage_limit >= 1", name="usage_limit_positive"),
        CheckConstraint(
            "per_user_limit IS NULL OR per_user_limit >= 1", name="per_user_limit_positive"
        ),
    )

    code: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), unique=True)
    discount_type: Mapped[DiscountType] = mapped_column(
        Enum(
            DiscountType,
            name="discount_type",
            values_callable=lambda members: [m.value for m in members],
        )
    )
    discount_value: Mapped[int] = mapped_column(BigInteger)
    # Cap on the discount of one checkout, santim. Null: no cap.
    max_discount_santim: Mapped[int | None] = mapped_column(BigInteger)
    # The checkout's item subtotal must be at least this, santim.
    min_subtotal_santim: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    valid_from: Mapped[datetime]
    # Null: no end.
    valid_to: Mapped[datetime | None]
    # Null: unlimited.
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    per_user_limit: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
