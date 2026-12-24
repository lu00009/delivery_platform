import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.catalog.icons import IconKey
from app.modules.orders.models import CheckoutGroupStatus, OrderStatus, PaymentMethod
from app.modules.promos.schemas import PromoCodeText

# ---------------------------------------------------------------------------
# Requests


class QuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_id: uuid.UUID = Field(description="One of the customer's saved addresses.")
    promo_code: PromoCodeText | None = Field(
        default=None, description="Matched case-insensitively."
    )


class PlaceIn(BaseModel):
    """No amounts are accepted: the server places exactly what it quoted."""

    model_config = ConfigDict(extra="forbid")

    quote_id: uuid.UUID
    payment_method: PaymentMethod


# ---------------------------------------------------------------------------
# Quote


class QuoteGroupOut(BaseModel):
    """One merchant's part of the checkout: it becomes one order."""

    merchant_id: uuid.UUID
    merchant_name: str
    distance_m: int = Field(description="Road distance (straight line x 1.3) the fee is based on.")
    subtotal_santim: int
    delivery_fee_santim: int
    service_fee_santim: int
    discount_santim: int = Field(description="This order's share of the promo discount.")
    total_santim: int = Field(description="subtotal + delivery_fee + service_fee - discount.")


class QuoteOut(BaseModel):
    quote_id: uuid.UUID
    expires_at: datetime = Field(description="Place the order before this, or quote again.")
    address_id: uuid.UUID
    promo_code: str | None
    settings_version: int
    groups: list[QuoteGroupOut] = Field(description="In the order the merchants entered the cart.")
    subtotal_santim: int
    delivery_fee_santim: int
    service_fee_santim: int
    discount_santim: int
    total_santim: int = Field(description="What the customer pays.")


# ---------------------------------------------------------------------------
# Placed orders


class OrderItemOptionOut(BaseModel):
    option_id: uuid.UUID
    group_name: str
    name: str
    price_delta_santim: int


class OrderItemOut(BaseModel):
    # icon_key has a default only for old stored responses; it is always sent.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: uuid.UUID
    product_id: uuid.UUID | None
    product_name: str
    # Responses stored for Idempotency-Key replays before icons existed have no icon_key.
    icon_key: IconKey = Field(
        default=IconKey.ITEM_DEFAULT, description="The product's icon when the order was placed."
    )
    options: list[OrderItemOptionOut]
    unit_price_santim: int
    quantity: int
    line_total_santim: int
    note: str | None


class DeliveryAddressOut(BaseModel):
    latitude: float
    longitude: float
    address_text: str
    landmark: str | None
    instructions: str | None
    contact_phone: str


class OrderOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    merchant_id: uuid.UUID
    merchant_name: str
    status: OrderStatus
    delivery_address: DeliveryAddressOut
    distance_m: int
    subtotal_santim: int
    delivery_fee_santim: int
    service_fee_santim: int
    discount_santim: int
    total_santim: int
    items: list[OrderItemOut]
    created_at: datetime


class PlaceOut(BaseModel):
    checkout_group_id: uuid.UUID
    status: CheckoutGroupStatus
    payment_method: PaymentMethod
    promo_code: str | None
    discount_santim: int
    total_santim: int = Field(description="Sum of the orders' totals: what the customer pays.")
    orders: list[OrderOut]
    created_at: datetime
