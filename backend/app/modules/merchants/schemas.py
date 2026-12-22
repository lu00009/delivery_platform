import uuid
from datetime import datetime, time
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.addresses.schemas import AddressText, Latitude, Longitude
from app.modules.merchants.models import (
    MerchantCategory,
    MerchantDocumentStatus,
    MerchantDocumentType,
    MerchantStaffRole,
    MerchantStatus,
)
from app.modules.platform_settings.models import MAX_COMMISSION_RATE_BPS
from app.modules.uploads.schemas import ObjectKey

MerchantName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
PhoneIn = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
PrepTime = Annotated[int, Field(ge=1, le=240, description="Default preparation time, minutes.")]
Weekday = Annotated[int, Field(ge=0, le=6, description="0 = Monday ... 6 = Sunday.")]


class HoursIn(BaseModel):
    """One weekday: ``{"weekday": 6, "closed": true}`` or opening and closing times."""

    model_config = ConfigDict(extra="forbid")

    weekday: Weekday
    closed: bool = False
    opens_at: time | None = Field(default=None, examples=["08:00"])
    closes_at: time | None = Field(
        default=None,
        examples=["22:00"],
        description="Local time (Africa/Addis_Ababa). Before opens_at: closes after midnight.",
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.closed:
            if self.opens_at is not None or self.closes_at is not None:
                raise ValueError("a closed day has no opens_at or closes_at")
            return self
        if self.opens_at is None or self.closes_at is None:
            raise ValueError("opens_at and closes_at are required unless closed is true")
        if self.opens_at.tzinfo is not None or self.closes_at.tzinfo is not None:
            raise ValueError("times are local (Africa/Addis_Ababa) and carry no offset")
        if self.opens_at == self.closes_at:
            raise ValueError("opens_at and closes_at must differ")
        return self


def _check_unique_weekdays(hours: list[HoursIn] | None) -> None:
    if hours is not None and len({h.weekday for h in hours}) != len(hours):
        raise ValueError("each weekday may appear at most once in hours")


class _MerchantFieldsIn(BaseModel):
    """Fields shared by create and update."""

    model_config = ConfigDict(extra="forbid")

    description: Description | None = Field(default=None, description="Send null to remove it.")
    phone: PhoneIn | None = Field(
        default=None, description="Ethiopian mobile number. Send null to remove it."
    )
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    address_text: AddressText | None = Field(default=None, description="Send null to remove it.")
    logo_key: ObjectKey | None = Field(
        default=None, description="object_key of a confirmed merchant_logo upload, or null."
    )
    cover_key: ObjectKey | None = Field(
        default=None, description="object_key of a confirmed merchant_logo upload, or null."
    )
    prep_time_default_min: PrepTime | None = None
    hours: list[HoursIn] | None = Field(
        default=None,
        max_length=7,
        description="Replaces the whole week. Weekdays left out have no hours (closed).",
    )

    @model_validator(mode="after")
    def _check_fields(self) -> Self:
        sent = self.model_fields_set
        if ("latitude" in sent) != ("longitude" in sent) or (
            (self.latitude is None) != (self.longitude is None)
        ):
            raise ValueError("latitude and longitude must be sent together")
        for name in ("prep_time_default_min", "hours"):
            if name in sent and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        _check_unique_weekdays(self.hours)
        return self


class MerchantCreateIn(_MerchantFieldsIn):
    name: MerchantName
    category: MerchantCategory


class MerchantUpdateIn(_MerchantFieldsIn):
    """Only the fields sent change."""

    name: MerchantName | None = None
    category: MerchantCategory | None = Field(
        default=None, description="Only while draft or rejected (409 CATEGORY_LOCKED)."
    )
    is_open: bool | None = None

    @model_validator(mode="after")
    def _not_null(self) -> Self:
        for name in ("name", "category", "is_open"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class DocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: MerchantDocumentType
    object_key: ObjectKey = Field(description="object_key of a confirmed merchant_doc upload.")


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason = Field(description="Shown to the merchant owner.")


class CommissionIn(BaseModel):
    """This merchant's own commission, instead of the platform's."""

    model_config = ConfigDict(extra="forbid")

    commission_rate_bps: int | None = Field(
        ge=0,
        le=MAX_COMMISSION_RATE_BPS,
        description="Basis points (1000 = 10 %); null to use the platform default again. "
        "Applies to orders placed from now on.",
    )


class HoursOut(BaseModel):
    weekday: int
    closed: bool
    opens_at: time | None
    closes_at: time | None


class DocumentOut(BaseModel):
    id: uuid.UUID
    type: MerchantDocumentType
    status: MerchantDocumentStatus
    created_at: datetime


class AdminDocumentOut(DocumentOut):
    url: str = Field(description="Presigned download URL, valid for url_expires_in seconds.")
    url_expires_in: int
    content_type: str = Field(
        examples=["application/pdf"],
        description="image/jpeg, image/png, image/webp or application/pdf.",
    )


class _MerchantBaseOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str | None = Field(description="Public URL name, fixed at creation.")
    category: MerchantCategory
    description: str | None
    phone: str | None
    latitude: float | None
    longitude: float | None
    address_text: str | None
    logo_key: str | None
    logo_url: str | None
    cover_key: str | None
    cover_url: str | None
    status: MerchantStatus
    rejection_reason: str | None
    is_open: bool
    prep_time_default_min: int
    hours: list[HoursOut] = Field(description="Ordered by weekday.")
    created_at: datetime
    updated_at: datetime


class MerchantOut(_MerchantBaseOut):
    documents: list[DocumentOut]


class MerchantOwnerMeOut(MerchantOut):
    """``GET /merchants/me`` for the owner: everything, documents included."""

    view: Literal["owner"] = "owner"


class MerchantStaffMeOut(BaseModel):
    """``GET /merchants/me`` for staff: the store's information only."""

    view: Literal["staff"] = "staff"
    id: uuid.UUID
    name: str
    slug: str | None
    category: MerchantCategory
    description: str | None
    phone: str | None
    latitude: float | None
    longitude: float | None
    address_text: str | None
    logo_url: str | None
    cover_url: str | None
    is_open: bool
    prep_time_default_min: int
    hours: list[HoursOut] = Field(description="Ordered by weekday.")


MerchantMeOut = Annotated[MerchantOwnerMeOut | MerchantStaffMeOut, Field(discriminator="view")]


class MerchantAdminOut(_MerchantBaseOut):
    owner_user_id: uuid.UUID
    commission_rate_bps: int | None = Field(description="Null: the platform default applies.")
    documents: list[AdminDocumentOut]


class MerchantSummaryOut(BaseModel):
    id: uuid.UUID
    owner_user_id: uuid.UUID
    name: str
    category: MerchantCategory
    status: MerchantStatus
    phone: str | None
    address_text: str | None
    created_at: datetime
    updated_at: datetime


class StoreStatusOut(BaseModel):
    merchant_id: uuid.UUID
    is_open: bool = Field(
        description="The manual switch. Customers can order only while it is on, the merchant "
        "is approved and its opening hours say open."
    )
    updated_at: datetime


class StaffInviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: PhoneIn = Field(
        examples=["0911223344"],
        description="Ethiopian mobile number. They sign in with it in the merchant app or portal.",
    )


class StaffOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role: MerchantStaffRole
    phone: str | None
    full_name: str | None
    has_signed_in: bool = Field(description="False until they first sign in.")
    created_at: datetime


class StaffListOut(BaseModel):
    items: list[StaffOut] = Field(description="The owner first, then staff by when they joined.")


class MerchantCategoryStateOut(BaseModel):
    category: MerchantCategory
    is_active: bool = Field(
        description="Off: hidden from customers, and no new store can register in it."
    )
    merchant_count: int = Field(description="Merchants of this category, in any status.")
    updated_at: datetime | None = Field(description="Last switched; null if never.")


class MerchantCategoryStateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class MerchantCategoriesOut(BaseModel):
    categories: list[MerchantCategory] = Field(
        description="The categories on, in display order (food, grocery_shop, pharmacy)."
    )
