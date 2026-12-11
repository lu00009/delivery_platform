import uuid
from datetime import UTC, datetime
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.modules.promos.models import (
    CODE_MAX_LENGTH,
    CODE_MIN_LENGTH,
    MAX_DISCOUNT_SANTIM,
    MAX_PERCENT_BPS,
    DiscountType,
)

CODE_INPUT_PATTERN = r"^[A-Za-z0-9_-]+$"

# Codes are matched case-insensitively: they are stored and compared upper case.
# The pattern is checked before the conversion, so it allows lower case too.
PromoCodeText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=CODE_MIN_LENGTH,
        max_length=CODE_MAX_LENGTH,
        pattern=CODE_INPUT_PATTERN,
    ),
]

Santim = Annotated[int, Field(ge=1, le=MAX_DISCOUNT_SANTIM)]
Limit = Annotated[int, Field(ge=1, le=1_000_000)]


class PromoCodeValues(BaseModel):
    """Every setting of a promo code except the code itself."""

    model_config = ConfigDict(extra="forbid")

    discount_type: DiscountType
    discount_value: int = Field(
        ge=1,
        le=MAX_DISCOUNT_SANTIM,
        description=(
            f"percent: basis points of the subtotal (1000 = 10 %, at most {MAX_PERCENT_BPS}); "
            "fixed: santim."
        ),
    )
    max_discount_santim: Santim | None = Field(
        default=None, description="Cap on one checkout's discount. Null: no cap."
    )
    min_subtotal_santim: int = Field(
        default=0, ge=0, le=MAX_DISCOUNT_SANTIM, description="Minimum item subtotal."
    )
    valid_from: AwareDatetime
    valid_to: AwareDatetime | None = Field(default=None, description="Null: no end.")
    usage_limit: Limit | None = Field(
        default=None, description="Redemptions across all customers. Null: unlimited."
    )
    per_user_limit: Limit | None = Field(
        default=None, description="Redemptions per customer. Null: unlimited."
    )
    is_active: bool = True

    @field_validator("valid_from", "valid_to")
    @classmethod
    def _to_utc(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(UTC) if value is not None else None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.discount_type == DiscountType.PERCENT and self.discount_value > MAX_PERCENT_BPS:
            raise ValueError(f"a percent discount_value is at most {MAX_PERCENT_BPS} (100 %)")
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be after valid_from")
        return self


class PromoCodeCreateIn(PromoCodeValues):
    code: PromoCodeText = Field(description="Letters, digits, '-' and '_'; stored upper case.")


class PromoCodeUpdateIn(BaseModel):
    """Only the fields sent change; the code itself cannot. Send null to clear a nullable field."""

    model_config = ConfigDict(extra="forbid")

    discount_type: DiscountType | None = None
    discount_value: int | None = Field(default=None, ge=1, le=MAX_DISCOUNT_SANTIM)
    max_discount_santim: Santim | None = None
    min_subtotal_santim: int | None = Field(default=None, ge=0, le=MAX_DISCOUNT_SANTIM)
    valid_from: AwareDatetime | None = None
    valid_to: AwareDatetime | None = None
    usage_limit: Limit | None = None
    per_user_limit: Limit | None = None
    is_active: bool | None = None

    @field_validator("valid_from", "valid_to")
    @classmethod
    def _to_utc(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(UTC) if value is not None else None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("send at least one field")
        nullable = {"max_discount_santim", "valid_to", "usage_limit", "per_user_limit"}
        for name in self.model_fields_set - nullable:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class PromoCodeOut(BaseModel):
    id: uuid.UUID
    code: str
    discount_type: DiscountType
    discount_value: int
    max_discount_santim: int | None
    min_subtotal_santim: int
    valid_from: datetime
    valid_to: datetime | None
    usage_limit: int | None
    per_user_limit: int | None
    is_active: bool
    used_count: int = Field(description="Checkouts that used the code and are not cancelled.")
    created_at: datetime
    updated_at: datetime
