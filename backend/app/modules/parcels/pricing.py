"""Parcel pricing and vehicle eligibility. Pure: no database, no clock.

The fee for a size follows the delivery fee's shape: ``base_fee_santim``
covers ``base_km`` of road distance; every metre beyond it costs
``per_km_santim / 1000``, rounded up to the santim; the total is capped at
``max_fee_santim``. The road distance is checkout's estimate for orders
(``app.modules.checkout.service.road_distance_m``). The courier earns
``courier_share_bps`` of the total, rounded half up; the platform keeps the rest as commission.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.modules.checkout.service import bps_of
from app.modules.couriers.models import VehicleType
from app.modules.parcels.models import ParcelSize
from app.modules.platform_settings.schemas import ParcelSettingsValues, ParcelSizePricing

METERS_PER_KM = 1_000

# Sizes a courier on a bicycle can carry. Every other vehicle (motorbike, car
# and any type added later) carries every size.
BICYCLE_SIZES = frozenset({ParcelSize.ENVELOPE, ParcelSize.SMALL, ParcelSize.MEDIUM})


@dataclass(frozen=True)
class ParcelPrice:
    base_fee_santim: int
    distance_fee_santim: int
    courier_earning_santim: int
    commission_santim: int

    @property
    def total_santim(self) -> int:
        return self.base_fee_santim + self.distance_fee_santim


def _km_to_m(km: Decimal) -> int:
    # Exact: kilometre settings have at most two decimals.
    return int(km * METERS_PER_KM)


def size_pricing(size: ParcelSize, settings: ParcelSettingsValues) -> ParcelSizePricing:
    pricing: ParcelSizePricing = getattr(settings.sizes, size.value)
    return pricing


def price_parcel(distance_m: int, size: ParcelSize, settings: ParcelSettingsValues) -> ParcelPrice:
    """The price of carrying a ``size`` parcel ``distance_m`` metres by road."""
    if distance_m < 0:
        raise ValueError("distance_m must be non-negative")
    pricing = size_pricing(size, settings)
    extra_m = max(0, distance_m - _km_to_m(pricing.base_km))
    extra_santim = -(-extra_m * pricing.per_km_santim // METERS_PER_KM)
    distance_fee = min(extra_santim, pricing.max_fee_santim - pricing.base_fee_santim)
    total = pricing.base_fee_santim + distance_fee
    courier = bps_of(total, settings.courier_share_bps)
    return ParcelPrice(
        base_fee_santim=pricing.base_fee_santim,
        distance_fee_santim=distance_fee,
        courier_earning_santim=courier,
        commission_santim=total - courier,
    )


def eligible_vehicle_types(size: ParcelSize) -> list[VehicleType]:
    """The vehicle types that may carry a ``size`` parcel, in ``VehicleType`` order.

    Bicycle: every size but large. Every other vehicle: every size.
    """
    return [
        vehicle
        for vehicle in VehicleType
        if vehicle != VehicleType.BICYCLE or size in BICYCLE_SIZES
    ]
