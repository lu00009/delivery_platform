import uuid
from enum import StrEnum

from pydantic import BaseModel, Field

from app.modules.catalog.icons import IconKey
from app.modules.catalog.schemas import OptionGroupOut
from app.modules.merchants.models import MerchantCategory
from app.modules.merchants.schemas import HoursOut


class MerchantSort(StrEnum):
    DISTANCE = "distance"
    RATING = "rating"


class MerchantCardOut(BaseModel):
    """A merchant in a list or in search results."""

    id: uuid.UUID
    slug: str | None
    name: str
    category: MerchantCategory
    description: str | None
    logo_url: str | None = Field(description="Small copy, when there is one.")
    cover_url: str | None = Field(description="Small copy, when there is one.")
    address_text: str | None
    latitude: float
    longitude: float
    distance_m: int = Field(description="Straight-line distance from lat/lng, metres.")
    is_open_now: bool = Field(
        description="Open by today's hours in Africa/Addis_Ababa and switched open by the merchant."
    )
    rating_avg: float | None = Field(description="1 to 5; null before the first rating.")
    rating_count: int
    prep_time_default_min: int


class PublicProductOut(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    platform_category_id: uuid.UUID | None
    name: str
    description: str | None
    price_santim: int = Field(description="Integer santim (1 ETB = 100 santim).")
    image_urls: list[str]
    thumbnail_url: str | None = Field(
        description="The first photo, small, for lists; the photo itself if it has no small copy."
    )
    icon_key: IconKey = Field(description="Icon to show when the product has no photo.")
    requires_prescription: bool
    option_groups: list[OptionGroupOut] = Field(description="Only available options are listed.")


class PublicSectionOut(BaseModel):
    id: uuid.UUID
    name: str
    product_count: int = Field(description="Products customers can see in this section.")
    products: list[PublicProductOut] = Field(
        description="The first page, for the first section only; empty for the others. "
        "Load more with GET /merchants/{id_or_slug}/products?section_id=..."
    )
    next_cursor: str | None = Field(
        description="Cursor of the next page of this section's products, if any were loaded."
    )


class ProductPageOut(BaseModel):
    items: list[PublicProductOut]
    next_cursor: str | None = Field(
        description="Pass as cursor for the next page; null at the end."
    )


class MerchantDetailOut(BaseModel):
    id: uuid.UUID
    slug: str | None
    name: str
    category: MerchantCategory
    description: str | None
    logo_url: str | None
    cover_url: str | None
    address_text: str | None
    latitude: float
    longitude: float
    distance_m: int | None = Field(description="Null unless lat and lng are sent.")
    is_open_now: bool
    rating_avg: float | None
    rating_count: int
    prep_time_default_min: int
    hours: list[HoursOut] = Field(description="Local times (Africa/Addis_Ababa), by weekday.")
    sections: list[PublicSectionOut] = Field(
        description="Sections with at least one available product, by sort_order."
    )


class MerchantRefOut(BaseModel):
    id: uuid.UUID
    slug: str | None
    name: str
    distance_m: int
    is_open_now: bool


class ProductMerchantOut(BaseModel):
    id: uuid.UUID
    slug: str | None
    name: str
    category: MerchantCategory
    logo_url: str | None
    is_open_now: bool


class ProductDetailOut(PublicProductOut):
    """One product for its own page (shared links), with the merchant selling it."""

    merchant: ProductMerchantOut


class ProductHitOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    price_santim: int
    image_urls: list[str]
    thumbnail_url: str | None = Field(
        description="The first photo, small, for lists; the photo itself if it has no small copy."
    )
    icon_key: IconKey = Field(description="Icon to show when the product has no photo.")
    requires_prescription: bool
    merchant: MerchantRefOut


class SearchOut(BaseModel):
    merchants: list[MerchantCardOut] = Field(description="Best match first, at most 20.")
    products: list[ProductHitOut] = Field(description="Best match first, at most 20.")
