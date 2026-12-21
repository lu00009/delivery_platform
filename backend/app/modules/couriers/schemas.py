import uuid
from datetime import date, datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.couriers.models import (
    INSURANCE_POLICY_NUMBER_MAX_LENGTH,
    CourierDocumentStatus,
    CourierDocumentType,
    CourierStatus,
    VehicleType,
)
from app.modules.uploads.schemas import ObjectKey

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
NationalIdNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=4, max_length=50, pattern=r"^[A-Za-z0-9/ -]+$"
    ),
]
PlateNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=2,
        max_length=20,
        pattern=r"^[A-Za-z0-9 -]+$",
    ),
]
InsurancePolicyNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=2,
        max_length=INSURANCE_POLICY_NUMBER_MAX_LENGTH,
        pattern=r"^[A-Za-z0-9/ .-]+$",
    ),
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class _CourierFieldsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    national_id_number: NationalIdNumber | None = Field(
        default=None, description="Required to submit. Send null to remove it."
    )
    plate_number: PlateNumber | None = Field(
        default=None,
        description=(
            "Motorbike, bajaj and car only (422 PLATE_NUMBER_NOT_ALLOWED otherwise); required "
            "for them to submit. Stored in upper case. Changing to a vehicle without plates "
            "clears it."
        ),
    )
    insurance_policy_number: InsurancePolicyNumber | None = Field(
        default=None,
        description=(
            "The vehicle insurance policy number. Motorbike, bajaj and car only (422 "
            "INSURANCE_NOT_ALLOWED otherwise); required for them to submit. Stored in upper "
            "case. Changing to a vehicle without insurance clears it."
        ),
    )
    insurance_expires_on: date | None = Field(
        default=None,
        description=(
            "The last day the vehicle insurance is valid. Motorbike, bajaj and car only (422 "
            "INSURANCE_NOT_ALLOWED otherwise); required for them to submit, and submitting "
            "after it is a 422 INSURANCE_EXPIRED."
        ),
    )


class CourierCreateIn(_CourierFieldsIn):
    full_name: FullName
    vehicle_type: VehicleType


class CourierUpdateIn(_CourierFieldsIn):
    """Only the fields sent change."""

    full_name: FullName | None = None
    vehicle_type: VehicleType | None = None

    @model_validator(mode="after")
    def _not_null(self) -> Self:
        for name in ("full_name", "vehicle_type"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class DocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: CourierDocumentType
    object_key: ObjectKey = Field(description="object_key of a confirmed courier_doc upload.")


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason = Field(description="Shown to the courier.")


class DocumentOut(BaseModel):
    id: uuid.UUID
    type: CourierDocumentType
    status: CourierDocumentStatus
    created_at: datetime


class AdminDocumentOut(DocumentOut):
    url: str = Field(description="Presigned download URL, valid for url_expires_in seconds.")
    url_expires_in: int
    content_type: str = Field(
        examples=["application/pdf"],
        description="image/jpeg, image/png, image/webp or application/pdf.",
    )


class _CourierBaseOut(BaseModel):
    id: uuid.UUID
    full_name: str
    national_id_number: str | None
    vehicle_type: VehicleType
    plate_number: str | None
    insurance_policy_number: str | None
    insurance_expires_on: date | None
    status: CourierStatus
    rejection_reason: str | None
    is_online: bool
    rating_avg: float | None = Field(description="Null until the first rating.")
    rating_count: int
    required_documents: list[CourierDocumentType] = Field(
        description="Document types needed to submit with the current vehicle type."
    )
    created_at: datetime
    updated_at: datetime


class CourierOut(_CourierBaseOut):
    documents: list[DocumentOut]


class CourierAdminOut(_CourierBaseOut):
    user_id: uuid.UUID
    phone: str | None = Field(description="The courier's login phone.")
    current_order_count: int
    last_location_at: datetime | None
    documents: list[AdminDocumentOut]


class CourierSummaryOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    phone: str | None = Field(description="The courier's login phone.")
    vehicle_type: VehicleType
    plate_number: str | None
    insurance_expires_on: date | None = Field(
        description="Motor vehicles only; null until the courier enters it."
    )
    status: CourierStatus
    is_online: bool
    created_at: datetime
    updated_at: datetime
