import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeEngine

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
MAX_BPS = 10_000  # 100 %
MAX_FREE_WAIT_MIN = 120
MAX_DECLARED_VALUE_SANTIM = 10_000_000  # 100,000 ETB: the most an admin may allow
MAX_MIN_WITHDRAWAL_SANTIM = 1_000_000  # 10,000 ETB
MAX_WITHDRAWALS_PER_DAY = 50

# AdamaGo Send parcel sizes, smallest first. The parcels module has the enum;
# the settings hold one pricing row per size, in columns parcel_<size>_*.
PARCEL_SIZES = ("envelope", "small", "medium", "large")
PARCEL_SIZE_PRICING_FIELDS = ("base_fee_santim", "base_km", "per_km_santim", "max_fee_santim")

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

# Parcel settings (AdamaGo Send), added later: each column's server default.
PARCEL_SIZE_DEFAULTS: dict[str, dict[str, object]] = {
    "envelope": {
        "base_fee_santim": 4_000,
        "base_km": Decimal("2.0"),
        "per_km_santim": 1_000,
        "max_fee_santim": 20_000,
    },
    "small": {
        "base_fee_santim": 5_000,
        "base_km": Decimal("2.0"),
        "per_km_santim": 1_200,
        "max_fee_santim": 25_000,
    },
    "medium": {
        "base_fee_santim": 7_000,
        "base_km": Decimal("2.0"),
        "per_km_santim": 1_500,
        "max_fee_santim": 35_000,
    },
    "large": {
        "base_fee_santim": 10_000,
        "base_km": Decimal("2.0"),
        "per_km_santim": 2_000,
        "max_fee_santim": 50_000,
    },
}
PARCEL_DEFAULT_VALUES: dict[str, object] = {
    "parcels_enabled": False,
    **{
        f"parcel_{size}_{field}": value
        for size, fields in PARCEL_SIZE_DEFAULTS.items()
        for field, value in fields.items()
    },
    "parcel_free_wait_min": 10,
    "parcel_wait_fee_per_min_santim": 200,
    "parcel_cancellation_fee_santim": 3_000,
    "parcel_return_fee_bps": 5_000,
    "parcel_max_declared_value_santim": 500_000,
    "parcel_courier_share_bps": 8_000,
}

# Withdrawal settings, added later still: each column's server default.
WITHDRAWAL_DEFAULT_VALUES: dict[str, int] = {
    "min_withdrawal_santim": 10_000,
    "max_withdrawals_per_day": 3,
    "withdrawal_fee_santim": 0,
}


def _parcel_checks() -> tuple[tuple[str, str], ...]:
    """(name, condition) of each parcel column's check; the migration creates the same."""
    checks: list[tuple[str, str]] = []
    for size in PARCEL_SIZES:
        p = f"parcel_{size}_"
        checks += [
            (f"{p}base_fee_santim_range", f"{p}base_fee_santim BETWEEN 0 AND {MAX_FEE_SANTIM}"),
            (f"{p}base_km_range", f"{p}base_km BETWEEN 0 AND {MAX_DELIVERY_BASE_KM}"),
            (f"{p}per_km_santim_range", f"{p}per_km_santim BETWEEN 0 AND {MAX_FEE_SANTIM}"),
            (
                f"{p}max_fee_santim_range",
                f"{p}max_fee_santim BETWEEN {p}base_fee_santim AND {MAX_FEE_SANTIM}",
            ),
        ]
    return (
        *checks,
        ("parcel_free_wait_min_range", f"parcel_free_wait_min BETWEEN 0 AND {MAX_FREE_WAIT_MIN}"),
        (
            "parcel_wait_fee_per_min_santim_range",
            f"parcel_wait_fee_per_min_santim BETWEEN 0 AND {MAX_FEE_SANTIM}",
        ),
        (
            "parcel_cancellation_fee_santim_range",
            f"parcel_cancellation_fee_santim BETWEEN 0 AND {MAX_FEE_SANTIM}",
        ),
        ("parcel_return_fee_bps_range", f"parcel_return_fee_bps BETWEEN 0 AND {MAX_BPS}"),
        (
            "parcel_max_declared_value_santim_range",
            f"parcel_max_declared_value_santim BETWEEN 0 AND {MAX_DECLARED_VALUE_SANTIM}",
        ),
        ("parcel_courier_share_bps_range", f"parcel_courier_share_bps BETWEEN 0 AND {MAX_BPS}"),
    )


PARCEL_CHECKS = _parcel_checks()


def _parcel_column(type_: type[TypeEngine[Any]] | TypeEngine[Any], name: str) -> Any:
    """A parcel setting column with its default in Python and in the database."""
    default = PARCEL_DEFAULT_VALUES[name]
    return mapped_column(type_, default=default, server_default=str(default))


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
        *(CheckConstraint(condition, name=name) for name, condition in PARCEL_CHECKS),
        CheckConstraint(
            f"min_withdrawal_santim BETWEEN 1 AND {MAX_MIN_WITHDRAWAL_SANTIM}",
            name="min_withdrawal_santim_range",
        ),
        CheckConstraint(
            f"max_withdrawals_per_day BETWEEN 1 AND {MAX_WITHDRAWALS_PER_DAY}",
            name="max_withdrawals_per_day_range",
        ),
        # Below the minimum, so a withdrawal always sends something.
        CheckConstraint(
            "withdrawal_fee_santim >= 0 AND withdrawal_fee_santim < min_withdrawal_santim",
            name="withdrawal_fee_santim_range",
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

    # AdamaGo Send (parcels). Every column has a server default, so a version
    # saved by a release that predates them gets the defaults.
    parcels_enabled: Mapped[bool] = mapped_column(default=False, server_default="false")
    parcel_envelope_base_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_envelope_base_fee_santim"
    )
    parcel_envelope_base_km: Mapped[Decimal] = _parcel_column(
        Numeric(5, 2), "parcel_envelope_base_km"
    )
    parcel_envelope_per_km_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_envelope_per_km_santim"
    )
    parcel_envelope_max_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_envelope_max_fee_santim"
    )
    parcel_small_base_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_small_base_fee_santim"
    )
    parcel_small_base_km: Mapped[Decimal] = _parcel_column(Numeric(5, 2), "parcel_small_base_km")
    parcel_small_per_km_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_small_per_km_santim"
    )
    parcel_small_max_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_small_max_fee_santim"
    )
    parcel_medium_base_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_medium_base_fee_santim"
    )
    parcel_medium_base_km: Mapped[Decimal] = _parcel_column(Numeric(5, 2), "parcel_medium_base_km")
    parcel_medium_per_km_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_medium_per_km_santim"
    )
    parcel_medium_max_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_medium_max_fee_santim"
    )
    parcel_large_base_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_large_base_fee_santim"
    )
    parcel_large_base_km: Mapped[Decimal] = _parcel_column(Numeric(5, 2), "parcel_large_base_km")
    parcel_large_per_km_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_large_per_km_santim"
    )
    parcel_large_max_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_large_max_fee_santim"
    )
    # Waiting at pickup or drop-off is free for this long, then costs per minute.
    parcel_free_wait_min: Mapped[int] = _parcel_column(Integer, "parcel_free_wait_min")
    parcel_wait_fee_per_min_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_wait_fee_per_min_santim"
    )
    parcel_cancellation_fee_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_cancellation_fee_santim"
    )
    # Returning an undeliverable parcel costs this share of the original fee.
    parcel_return_fee_bps: Mapped[int] = _parcel_column(Integer, "parcel_return_fee_bps")
    parcel_max_declared_value_santim: Mapped[int] = _parcel_column(
        BigInteger, "parcel_max_declared_value_santim"
    )
    # Courier's share of the parcel fee; the platform keeps the rest as commission.
    parcel_courier_share_bps: Mapped[int] = _parcel_column(Integer, "parcel_courier_share_bps")

    # Withdrawals by couriers and merchants. The weekly payout has no fee.
    min_withdrawal_santim: Mapped[int] = mapped_column(
        BigInteger, default=10_000, server_default="10000"
    )
    max_withdrawals_per_day: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    withdrawal_fee_santim: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
