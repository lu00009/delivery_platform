"""The pure parcel pricing and vehicle eligibility, at their boundaries."""

from decimal import Decimal
from typing import Any

import pytest

from app.modules.couriers.models import VehicleType
from app.modules.parcels.models import ParcelSize
from app.modules.parcels.pricing import eligible_vehicle_types, price_parcel
from app.modules.platform_settings.models import PARCEL_SIZE_DEFAULTS
from app.modules.platform_settings.schemas import ParcelSettingsValues

# Distinct numbers per size, so a mix-up between sizes fails.
SIZES: dict[ParcelSize, dict[str, Any]] = {
    ParcelSize.ENVELOPE: {
        "base_fee_santim": 4_000,
        "base_km": Decimal("2.00"),
        "per_km_santim": 1_000,
        "max_fee_santim": 20_000,
    },
    ParcelSize.SMALL: {
        "base_fee_santim": 5_000,
        "base_km": Decimal("2.50"),
        "per_km_santim": 1_200,
        "max_fee_santim": 25_000,
    },
    ParcelSize.MEDIUM: {
        "base_fee_santim": 7_000,
        "base_km": Decimal("3.00"),
        "per_km_santim": 1_500,
        "max_fee_santim": 35_000,
    },
    ParcelSize.LARGE: {
        "base_fee_santim": 10_000,
        "base_km": Decimal("1.25"),
        "per_km_santim": 2_000,
        "max_fee_santim": 50_000,
    },
}


def settings(**overrides: Any) -> ParcelSettingsValues:
    values: dict[str, Any] = {
        "enabled": True,
        "sizes": {size.value: pricing for size, pricing in SIZES.items()},
        "on_foot_max_km": Decimal("3.00"),
        "free_wait_min": 10,
        "wait_fee_per_min_santim": 200,
        "cancellation_fee_santim": 3_000,
        "return_fee_bps": 5_000,
        "max_declared_value_santim": 500_000,
        "courier_share_bps": 8_000,
    }
    values.update(overrides)
    return ParcelSettingsValues.model_validate(values)


def base_m(size: ParcelSize) -> int:
    return int(SIZES[size]["base_km"] * 1000)


def cap_distance_m(size: ParcelSize) -> int:
    """The shortest distance whose fee reaches the cap."""
    s = SIZES[size]
    room: int = s["max_fee_santim"] - s["base_fee_santim"]
    per_km: int = s["per_km_santim"]
    # The smallest extra distance with ceil(extra * per_km / 1000) >= room.
    return base_m(size) + (room - 1) * 1000 // per_km + 1


@pytest.mark.parametrize("size", list(ParcelSize))
def test_zero_distance_costs_the_base_fee(size: ParcelSize) -> None:
    price = price_parcel(0, size, settings())

    assert price.base_fee_santim == SIZES[size]["base_fee_santim"]
    assert price.distance_fee_santim == 0
    assert price.total_santim == SIZES[size]["base_fee_santim"]


@pytest.mark.parametrize("size", list(ParcelSize))
def test_exactly_the_base_distance_costs_the_base_fee(size: ParcelSize) -> None:
    price = price_parcel(base_m(size), size, settings())

    assert price.distance_fee_santim == 0
    assert price.total_santim == SIZES[size]["base_fee_santim"]


@pytest.mark.parametrize("size", list(ParcelSize))
def test_one_metre_beyond_the_base_is_charged_rounded_up(size: ParcelSize) -> None:
    price = price_parcel(base_m(size) + 1, size, settings())

    # One metre costs per_km / 1000 santim (1.0 to 2.0 here), rounded up to the santim.
    per_km: int = SIZES[size]["per_km_santim"]
    assert price.distance_fee_santim == -(-per_km // 1000) > 0
    assert price.total_santim == SIZES[size]["base_fee_santim"] + price.distance_fee_santim


@pytest.mark.parametrize("size", list(ParcelSize))
def test_one_km_beyond_the_base_costs_per_km(size: ParcelSize) -> None:
    price = price_parcel(base_m(size) + 1_000, size, settings())

    assert price.distance_fee_santim == SIZES[size]["per_km_santim"]


@pytest.mark.parametrize("size", list(ParcelSize))
def test_the_fee_reaches_the_cap_and_stays_there(size: ParcelSize) -> None:
    cap = SIZES[size]["max_fee_santim"]
    at_cap = cap_distance_m(size)

    assert price_parcel(at_cap - 1, size, settings()).total_santim < cap
    assert price_parcel(at_cap, size, settings()).total_santim == cap
    assert price_parcel(at_cap + 1, size, settings()).total_santim == cap
    far = price_parcel(1_000_000, size, settings())
    assert far.total_santim == cap
    assert far.distance_fee_santim == cap - SIZES[size]["base_fee_santim"]


def test_a_cap_equal_to_the_base_fee_means_a_flat_fee() -> None:
    sizes = {s.value: p for s, p in SIZES.items()}
    sizes["small"] = {**SIZES[ParcelSize.SMALL], "max_fee_santim": 5_000}

    price = price_parcel(10_000, ParcelSize.SMALL, settings(sizes=sizes))

    assert price.total_santim == 5_000
    assert price.distance_fee_santim == 0


@pytest.mark.parametrize(
    ("total_distance_m", "share_bps", "courier", "commission"),
    [
        (0, 8_000, 3_200, 800),  # envelope base fee 4000
        (2_001, 8_000, 3_201, 800),  # 4001 * 0.8 = 3200.8 -> 3201
        (0, 10_000, 4_000, 0),
        (0, 0, 0, 4_000),
        (2_005, 3_333, 1_335, 2_670),  # 4005 * 0.3333 = 1334.87 -> 1335
    ],
)
def test_courier_share_rounds_half_up_and_the_rest_is_commission(
    total_distance_m: int, share_bps: int, courier: int, commission: int
) -> None:
    price = price_parcel(
        total_distance_m, ParcelSize.ENVELOPE, settings(courier_share_bps=share_bps)
    )

    assert price.courier_earning_santim == courier
    assert price.commission_santim == commission
    assert price.courier_earning_santim + price.commission_santim == price.total_santim


def test_negative_distance_is_refused() -> None:
    with pytest.raises(ValueError):
        price_parcel(-1, ParcelSize.SMALL, settings())


def test_the_defaults_price_every_size() -> None:
    defaults = settings(sizes={size: dict(values) for size, values in PARCEL_SIZE_DEFAULTS.items()})

    totals = [price_parcel(5_000, size, defaults).total_santim for size in ParcelSize]

    # Bigger parcels never cost less.
    assert totals == sorted(totals)


# ---------------------------------------------------------------------------
# Eligible vehicles

ALL = [
    VehicleType.BICYCLE,
    VehicleType.MOTORBIKE,
    VehicleType.CAR,
    VehicleType.ON_FOOT,
    VehicleType.BAJAJ,
]
NO_FOOT = [VehicleType.BICYCLE, VehicleType.MOTORBIKE, VehicleType.CAR, VehicleType.BAJAJ]
MOTOR = [VehicleType.MOTORBIKE, VehicleType.CAR, VehicleType.BAJAJ]


@pytest.mark.parametrize(
    ("size", "distance_m", "expected"),
    [
        (ParcelSize.ENVELOPE, 3_000, ALL),
        (ParcelSize.ENVELOPE, 3_001, NO_FOOT),
        (ParcelSize.SMALL, 0, ALL),
        (ParcelSize.SMALL, 3_001, NO_FOOT),
        (ParcelSize.MEDIUM, 0, NO_FOOT),
        (ParcelSize.MEDIUM, 50_000, NO_FOOT),
        (ParcelSize.LARGE, 0, MOTOR),
        (ParcelSize.LARGE, 50_000, MOTOR),
    ],
)
def test_eligible_vehicle_types(size: ParcelSize, distance_m: int, expected: list[str]) -> None:
    assert eligible_vehicle_types(distance_m, size, settings()) == expected


def test_on_foot_limit_follows_the_setting() -> None:
    nearer = settings(on_foot_max_km=Decimal("1.50"))

    assert VehicleType.ON_FOOT in eligible_vehicle_types(1_500, ParcelSize.ENVELOPE, nearer)
    assert VehicleType.ON_FOOT not in eligible_vehicle_types(1_501, ParcelSize.ENVELOPE, nearer)
