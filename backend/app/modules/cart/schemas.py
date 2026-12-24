import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.cart.models import MAX_ITEM_QUANTITY, NOTE_MAX_LENGTH
from app.modules.catalog.icons import IconKey

MAX_OPTIONS_PER_ITEM = 50

Quantity = Annotated[int, Field(ge=1, le=MAX_ITEM_QUANTITY)]
Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NOTE_MAX_LENGTH)
]
OptionIds = Annotated[
    list[uuid.UUID],
    Field(max_length=MAX_OPTIONS_PER_ITEM, description="Chosen option ids; order does not matter."),
]


def _check_unique(option_ids: list[uuid.UUID] | None) -> None:
    if option_ids is not None and len(set(option_ids)) != len(option_ids):
        raise ValueError("option_ids must not repeat")


class CartItemAddIn(BaseModel):
    """No price is accepted: the server prices every line from the catalog."""

    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    quantity: Quantity = 1
    option_ids: OptionIds = Field(default_factory=list)
    note: Note | None = Field(default=None, description="For the merchant, e.g. 'no onions'.")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_unique(self.option_ids)
        return self


class CartItemUpdateIn(BaseModel):
    """Only the fields sent change. ``option_ids`` replaces the whole selection."""

    model_config = ConfigDict(extra="forbid")

    quantity: Quantity | None = None
    option_ids: OptionIds | None = None
    note: Note | None = Field(default=None, description="Send null to remove it.")

    @model_validator(mode="after")
    def _check(self) -> Self:
        sent = self.model_fields_set
        if not sent:
            raise ValueError("send at least one of quantity, option_ids, note")
        for name in ("quantity", "option_ids"):
            if name in sent and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        _check_unique(self.option_ids)
        return self


class CartProblemCode(StrEnum):
    PRODUCT_UNAVAILABLE = "PRODUCT_UNAVAILABLE"
    PRICE_CHANGED = "PRICE_CHANGED"
    MERCHANT_CLOSED = "MERCHANT_CLOSED"
    OUT_OF_STOCK = "OUT_OF_STOCK"
    OPTION_INVALID = "OPTION_INVALID"


class CartItemProblemOut(BaseModel):
    """Why a line cannot be ordered as it is. Fields other than ``code`` depend on the code."""

    code: CartProblemCode
    old_unit_price_santim: int | None = Field(
        default=None, description="PRICE_CHANGED: the unit price when the line was last saved."
    )
    new_unit_price_santim: int | None = Field(
        default=None, description="PRICE_CHANGED: the unit price now."
    )
    available_qty: int | None = Field(default=None, description="OUT_OF_STOCK: units in stock.")
    option_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="OPTION_INVALID: chosen options that are gone or unavailable.",
    )
    group_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="OPTION_INVALID: option groups whose min/max selection is not met.",
    )


class CartOptionOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    name: str
    price_delta_santim: int


class CartItemOut(BaseModel):
    # icon_key has a default only for old stored responses; it is always sent.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    image_url: str | None
    # Responses stored for Idempotency-Key replays before icons existed have no icon_key.
    icon_key: IconKey = Field(
        default=IconKey.ITEM_DEFAULT, description="Icon to show when the product has no photo."
    )
    quantity: int
    note: str | None
    options: list[CartOptionOut] = Field(description="The chosen options that still exist.")
    unit_price_santim: int = Field(description="Current unit price: product plus options.")
    unit_price_snapshot_santim: int = Field(description="Unit price when last saved.")
    line_total_santim: int = Field(description="unit_price_santim times quantity.")
    problems: list[CartItemProblemOut]
    created_at: datetime
    updated_at: datetime


class CartMerchantOut(BaseModel):
    merchant_id: uuid.UUID
    name: str
    slug: str | None
    logo_url: str | None
    is_open_now: bool
    subtotal_santim: int = Field(
        description=(
            "Sum of line totals at current prices, leaving out lines with "
            "PRODUCT_UNAVAILABLE, OUT_OF_STOCK or OPTION_INVALID."
        )
    )
    items: list[CartItemOut]


class CartOut(BaseModel):
    merchants: list[CartMerchantOut] = Field(description="In the order they were first added.")
    max_merchants: int
    item_count: int = Field(description="Sum of quantities.")
    subtotal_santim: int = Field(description="Sum of the merchant subtotals.")
    has_problems: bool
