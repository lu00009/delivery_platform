import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.modules.platform_settings.models import (
    COURIER_OFFER_TIMEOUT_RANGE_SEC,
    MAX_BPS,
    MAX_COMMISSION_RATE_BPS,
    MAX_COURIER_SHARE_BPS,
    MAX_DECLARED_VALUE_SANTIM,
    MAX_DELIVERY_BASE_KM,
    MAX_DELIVERY_DISTANCE_KM,
    MAX_FEE_SANTIM,
    MAX_FREE_WAIT_MIN,
    MAX_MIN_ORDER_SANTIM,
    MAX_MIN_WITHDRAWAL_SANTIM,
    MAX_WITHDRAWALS_PER_DAY,
    MERCHANT_ACCEPT_TIMEOUT_RANGE_SEC,
)

FeeSantim = Annotated[int, Field(ge=0, le=MAX_FEE_SANTIM)]
# Kilometres with at most two decimals (10 m), stored as NUMERIC(5,2) and
# written to JSON as a number rather than pydantic's default decimal string.
Kilometres = Annotated[
    Decimal,
    Field(max_digits=5, decimal_places=2, allow_inf_nan=False),
    PlainSerializer(float, return_type=float, when_used="json"),
]


class PlatformSettingsValues(BaseModel):
    """Every admin-configurable setting.

    Also the ``PUT /admin/settings`` body, where every field is required.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    commission_rate_bps: int = Field(
        ge=0,
        le=MAX_COMMISSION_RATE_BPS,
        description="Platform commission on the order subtotal, in basis points (1000 = 10 %).",
    )
    delivery_base_fee_santim: FeeSantim = Field(
        description="Delivery fee for distances up to delivery_base_km."
    )
    delivery_base_km: Kilometres = Field(ge=0, le=MAX_DELIVERY_BASE_KM)
    delivery_per_km_santim: FeeSantim = Field(
        description="Charged pro rata for every metre beyond delivery_base_km."
    )
    delivery_max_fee_santim: FeeSantim = Field(
        description="Cap on the delivery fee; at least delivery_base_fee_santim."
    )
    service_fee_santim: FeeSantim
    courier_share_bps: int = Field(
        ge=0,
        le=MAX_COURIER_SHARE_BPS,
        description="Courier's share of the delivery fee, in basis points (8000 = 80 %).",
    )
    merchant_accept_timeout_sec: int = Field(
        ge=MERCHANT_ACCEPT_TIMEOUT_RANGE_SEC[0], le=MERCHANT_ACCEPT_TIMEOUT_RANGE_SEC[1]
    )
    courier_offer_timeout_sec: int = Field(
        ge=COURIER_OFFER_TIMEOUT_RANGE_SEC[0], le=COURIER_OFFER_TIMEOUT_RANGE_SEC[1]
    )
    max_delivery_distance_km: Kilometres = Field(gt=0, le=MAX_DELIVERY_DISTANCE_KM)
    min_order_santim: int = Field(ge=0, le=MAX_MIN_ORDER_SANTIM)
    allow_prescription_products: bool

    @model_validator(mode="after")
    def _max_fee_covers_base_fee(self) -> Self:
        if self.delivery_max_fee_santim < self.delivery_base_fee_santim:
            raise ValueError("delivery_max_fee_santim must be at least delivery_base_fee_santim")
        return self


class ParcelSizePricing(BaseModel):
    """The fee for one parcel size: like the delivery fee, base + pro rata per km, capped."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    base_fee_santim: FeeSantim = Field(description="Fee for road distances up to base_km.")
    base_km: Kilometres = Field(ge=0, le=MAX_DELIVERY_BASE_KM)
    per_km_santim: FeeSantim = Field(description="Charged pro rata for every metre beyond base_km.")
    max_fee_santim: FeeSantim = Field(description="Cap on the fee; at least base_fee_santim.")

    @model_validator(mode="after")
    def _max_fee_covers_base_fee(self) -> Self:
        if self.max_fee_santim < self.base_fee_santim:
            raise ValueError("max_fee_santim must be at least base_fee_santim")
        return self


class ParcelSizesPricing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    envelope: ParcelSizePricing
    small: ParcelSizePricing
    medium: ParcelSizePricing
    large: ParcelSizePricing


class ParcelSettingsValues(BaseModel):
    """AdamaGo Send (parcel delivery) settings; the ``PUT /admin/settings/parcels`` body."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: bool = Field(description="Off: customers cannot quote or send parcels (403).")
    sizes: ParcelSizesPricing
    free_wait_min: int = Field(ge=0, le=MAX_FREE_WAIT_MIN)
    wait_fee_per_min_santim: FeeSantim = Field(description="Charged after free_wait_min.")
    cancellation_fee_santim: FeeSantim
    return_fee_bps: int = Field(
        ge=0, le=MAX_BPS, description="Fee to return an undeliverable parcel, bps of its fee."
    )
    max_declared_value_santim: int = Field(ge=0, le=MAX_DECLARED_VALUE_SANTIM)
    courier_share_bps: int = Field(
        ge=0, le=MAX_BPS, description="Courier's share of the parcel fee (8000 = 80 %)."
    )


class WithdrawalSettingsValues(BaseModel):
    """Payouts to couriers and merchants; the ``PUT /admin/settings/withdrawals`` body."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    min_withdrawal_santim: int = Field(
        ge=1,
        le=MAX_MIN_WITHDRAWAL_SANTIM,
        description="Smallest withdrawal, and smallest balance the weekly payout pays.",
    )
    max_withdrawals_per_day: int = Field(
        ge=1, le=MAX_WITHDRAWALS_PER_DAY, description="Per courier or merchant and local day."
    )
    withdrawal_fee_santim: FeeSantim = Field(
        description="Taken out of each on-demand withdrawal; below min_withdrawal_santim. "
        "The weekly payout is free."
    )

    @model_validator(mode="after")
    def _fee_below_minimum(self) -> Self:
        if self.withdrawal_fee_santim >= self.min_withdrawal_santim:
            raise ValueError("withdrawal_fee_santim must be below min_withdrawal_santim")
        return self


class PlatformSettingsSnapshot(PlatformSettingsValues):
    """The settings of one version: what is cached and what pricing code reads."""

    id: uuid.UUID
    parcels: ParcelSettingsValues
    withdrawals: WithdrawalSettingsValues
    version: int = Field(ge=1, description="Orders store the version they were priced with.")


class PlatformSettingsOut(PlatformSettingsSnapshot):
    created_at: datetime = Field(description="When this version took effect.")
    created_by_user_id: uuid.UUID | None = Field(
        description="The admin who saved this version; null for the initial defaults."
    )
