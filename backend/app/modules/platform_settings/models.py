import uuid
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

# Allowed ranges, shared by the request schema and the table's check constraints.
MAX_COMMISSION_RATE_BPS = 5_000  # 50 %
MAX_COURIER_SHARE_BPS = 10_000  # 100 % of the delivery fee
MAX_FEE_SANTIM = 100_000  # 1,000 ETB: base, per-km, maximum and service fees
MAX_MIN_ORDER_SANTIM = 1_000_000  # 10,000 ETB
MAX_DELIVERY_BASE_KM = Decimal("50")
MAX_DELIVERY_DISTANCE_KM = Decimal("100")
MERCHANT_ACCEPT_TIMEOUT_RANGE_SEC = (30, 3_600)
COURIER_OFFER_TIMEOUT_RANGE_SEC = (10, 600)

# Version 1, inserted by the migration that creates the table.
DEFAULT_VALUES: dict[str, object] = {
    "commission_rate_bps": 1_000,
    "delivery_base_fee_santim": 4_000,
    "delivery_base_km": Decimal("2.0"),
    "delivery_per_km_santim": 1_000,
    "delivery_max_fee_santim": 20_000,
    "service_fee_santim": 0,
    "courier_share_bps": 8_000,
    "merchant_accept_timeout_sec": 300,
    "courier_offer_timeout_sec": 45,
    "max_delivery_distance_km": Decimal("15"),
    "min_order_santim": 5_000,
    "allow_prescription_products": False,
}


class PlatformSettings(IdTimestampMixin, Base):
    """One version of the admin-configurable platform settings.

    Rows are only ever inserted: every change adds a row with the next
    ``version``, and the row with the highest version is the one in force.
    Orders will reference the version they were priced with, so old versions
    are never updated or deleted. ``created_at`` is when the version took effect.
    """

    __tablename__ = "platform_settings"
    __table_args__ = (
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            f"commission_rate_bps BETWEEN 0 AND {MAX_COMMISSION_RATE_BPS}",
            name="commission_rate_bps_range",
        ),
        CheckConstraint(
            f"courier_share_bps BETWEEN 0 AND {MAX_COURIER_SHARE_BPS}",
            name="courier_share_bps_range",
        ),
        CheckConstraint(
            f"delivery_base_fee_santim BETWEEN 0 AND {MAX_FEE_SANTIM}",
            name="delivery_base_fee_santim_range",
        ),
        CheckConstraint(
            f"delivery_per_km_santim BETWEEN 0 AND {MAX_FEE_SANTIM}",
            name="delivery_per_km_santim_range",
        ),
        CheckConstraint(
            f"delivery_max_fee_santim BETWEEN delivery_base_fee_santim AND {MAX_FEE_SANTIM}",
            name="delivery_max_fee_santim_range",
        ),
        CheckConstraint(
            f"service_fee_santim BETWEEN 0 AND {MAX_FEE_SANTIM}",
            name="service_fee_santim_range",
        ),
        CheckConstraint(
            f"min_order_santim BETWEEN 0 AND {MAX_MIN_ORDER_SANTIM}",
            name="min_order_santim_range",
        ),
        CheckConstraint(
            f"delivery_base_km BETWEEN 0 AND {MAX_DELIVERY_BASE_KM}",
            name="delivery_base_km_range",
        ),
        CheckConstraint(
            f"max_delivery_distance_km > 0 AND max_delivery_distance_km <= "
            f"{MAX_DELIVERY_DISTANCE_KM}",
            name="max_delivery_distance_km_range",
        ),
        CheckConstraint(
            "merchant_accept_timeout_sec BETWEEN "
            f"{MERCHANT_ACCEPT_TIMEOUT_RANGE_SEC[0]} AND {MERCHANT_ACCEPT_TIMEOUT_RANGE_SEC[1]}",
            name="merchant_accept_timeout_sec_range",
        ),
        CheckConstraint(
            "courier_offer_timeout_sec BETWEEN "
            f"{COURIER_OFFER_TIMEOUT_RANGE_SEC[0]} AND {COURIER_OFFER_TIMEOUT_RANGE_SEC[1]}",
            name="courier_offer_timeout_sec_range",
        ),
    )

    version: Mapped[int] = mapped_column(Integer, unique=True)
    # Null for version 1, which the migration inserts.
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )

    # Basis points of the order subtotal kept by the platform (1000 = 10 %).
    commission_rate_bps: Mapped[int] = mapped_column(Integer)
    delivery_base_fee_santim: Mapped[int] = mapped_column(BigInteger)
    # The base fee covers this distance; every metre beyond it is charged pro rata.
    delivery_base_km: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    delivery_per_km_santim: Mapped[int] = mapped_column(BigInteger)
    delivery_max_fee_santim: Mapped[int] = mapped_column(BigInteger)
    service_fee_santim: Mapped[int] = mapped_column(BigInteger)
    # Basis points of the delivery fee paid to the courier.
    courier_share_bps: Mapped[int] = mapped_column(Integer)
    merchant_accept_timeout_sec: Mapped[int] = mapped_column(Integer)
    courier_offer_timeout_sec: Mapped[int] = mapped_column(Integer)
    max_delivery_distance_km: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    min_order_santim: Mapped[int] = mapped_column(BigInteger)
    allow_prescription_products: Mapped[bool]
