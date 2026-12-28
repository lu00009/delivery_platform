import uuid
from datetime import datetime
from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.catalog.icons import IconKey
from app.modules.catalog.models import (
    CATEGORY_NAME_MAX_LENGTH,
    CATEGORY_SLUG_MAX_LENGTH,
    OPTION_NAME_MAX_LENGTH,
    PRODUCT_DESCRIPTION_MAX_LENGTH,
    PRODUCT_NAME_MAX_LENGTH,
    SECTION_NAME_MAX_LENGTH,
)
from app.modules.merchants.models import SLUG_PATTERN, MerchantCategory
from app.modules.uploads.schemas import ObjectKey

MAX_PRODUCT_IMAGES = 5
MAX_OPTIONS_PER_GROUP = 50
MAX_BULK_PRODUCTS = 200
MAX_IMPORT_ROWS = 500
# 1,000,000.00 ETB: far above any real item, low enough to catch a typo in santim.
MAX_PRICE_SANTIM = 100_000_000
MAX_STOCK_QTY = 1_000_000
MAX_SELECT = 50


CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CATEGORY_NAME_MAX_LENGTH)
]
SectionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SECTION_NAME_MAX_LENGTH)
]
ProductName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=PRODUCT_NAME_MAX_LENGTH)
]
ProductDescription = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=PRODUCT_DESCRIPTION_MAX_LENGTH
    ),
]
OptionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=OPTION_NAME_MAX_LENGTH)
]
CategorySlug = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=CATEGORY_SLUG_MAX_LENGTH,
        pattern=SLUG_PATTERN,
    ),
]
SortOrder = Annotated[int, Field(ge=0, le=100_000, description="Lower comes first.")]
PriceSantim = Annotated[
    int, Field(gt=0, le=MAX_PRICE_SANTIM, description="Integer santim (1 ETB = 100 santim).")
]
PriceDeltaSantim = Annotated[
    int, Field(ge=0, le=MAX_PRICE_SANTIM, description="Added to the product price, santim.")
]
StockQty = Annotated[
    int, Field(ge=0, le=MAX_STOCK_QTY, description="Units in stock; null means not tracked.")
]
SelectCount = Annotated[int, Field(ge=0, le=MAX_SELECT)]


class _PartialIn(BaseModel):
    """An update body: only the fields sent change; ``not_null_fields`` cannot be sent as null."""

    model_config = ConfigDict(extra="forbid")
    not_null_fields: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def _check_not_null(self) -> Self:
        for name in self.not_null_fields:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


# ---------------------------------------------------------------------------
# Platform categories


class CategoryCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_id: uuid.UUID | None = Field(
        default=None,
        description="Null for a root; the parent must have the same merchant_category.",
    )
    name_en: CategoryName
    name_am: CategoryName
    name_om: CategoryName
    slug: CategorySlug = Field(examples=["burgers"])
    merchant_category: MerchantCategory = Field(description="Fixed after creation.")
    is_active: bool = True
    sort_order: SortOrder = 0
    icon_key: IconKey | None = Field(
        default=None,
        description="An active category always has one: left out, it is picked from the names; "
        "null is refused (CATEGORY_ICON_REQUIRED).",
    )


class CategoryUpdateIn(_PartialIn):
    not_null_fields = ("name_en", "name_am", "name_om", "slug", "is_active", "sort_order")

    parent_id: uuid.UUID | None = Field(default=None, description="Send null to make it a root.")
    name_en: CategoryName | None = None
    name_am: CategoryName | None = None
    name_om: CategoryName | None = None
    slug: CategorySlug | None = None
    is_active: bool | None = None
    sort_order: SortOrder | None = None
    icon_key: IconKey | None = Field(
        default=None, description="Null only for an inactive category (CATEGORY_ICON_REQUIRED)."
    )


class CategoryReorderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merchant_category: MerchantCategory
    parent_id: uuid.UUID | None = Field(description="The siblings' parent; null for the roots.")
    ordered_ids: list[uuid.UUID] = Field(
        min_length=1,
        max_length=1000,
        description="Every category under this parent, in the new order.",
    )


class CategoryAdminOut(BaseModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    name_en: str
    name_am: str
    name_om: str
    slug: str
    merchant_category: MerchantCategory
    is_active: bool
    sort_order: int
    icon_key: IconKey | None
    created_at: datetime
    updated_at: datetime


class CategoryTreeOut(BaseModel):
    id: uuid.UUID
    slug: str
    name_en: str
    name_am: str
    name_om: str
    merchant_category: MerchantCategory
    sort_order: int
    icon_key: IconKey
    children: list["CategoryTreeOut"]


class CategoryTreeListOut(BaseModel):
    items: list[CategoryTreeOut] = Field(
        description="Active root categories by sort_order, each with its active subcategories."
    )


# ---------------------------------------------------------------------------
# Menu sections


class SectionCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SectionName = Field(examples=["Breakfast"])
    sort_order: SortOrder = 0


class SectionUpdateIn(_PartialIn):
    not_null_fields = ("name", "sort_order")

    name: SectionName | None = None
    sort_order: SortOrder | None = None


class SectionOut(BaseModel):
    id: uuid.UUID
    name: str
    sort_order: int
    created_at: datetime
    updated_at: datetime


class SectionListOut(BaseModel):
    items: list[SectionOut] = Field(description="By sort_order, then creation.")


# ---------------------------------------------------------------------------
# Option groups and options


class OptionCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: OptionName = Field(examples=["Large"])
    price_delta_santim: PriceDeltaSantim = 0
    is_available: bool = True
    sort_order: SortOrder = 0


class OptionUpdateIn(_PartialIn):
    not_null_fields = ("name", "price_delta_santim", "is_available", "sort_order")

    name: OptionName | None = None
    price_delta_santim: PriceDeltaSantim | None = None
    is_available: bool | None = None
    sort_order: SortOrder | None = None


class OptionGroupCreateIn(BaseModel):
    """``min_select <= max_select``; ``required`` exactly when ``min_select >= 1``."""

    model_config = ConfigDict(extra="forbid")

    name: OptionName = Field(examples=["Size"])
    min_select: SelectCount = 0
    max_select: Annotated[int, Field(ge=1, le=MAX_SELECT)] = 1
    required: bool = False
    sort_order: SortOrder = 0
    options: list[OptionCreateIn] = Field(default_factory=list, max_length=MAX_OPTIONS_PER_GROUP)


class OptionGroupUpdateIn(_PartialIn):
    not_null_fields = ("name", "min_select", "max_select", "required", "sort_order")

    name: OptionName | None = None
    min_select: SelectCount | None = None
    max_select: Annotated[int, Field(ge=1, le=MAX_SELECT)] | None = None
    required: bool | None = None
    sort_order: SortOrder | None = None


class OptionOut(BaseModel):
    id: uuid.UUID
    name: str
    price_delta_santim: int
    is_available: bool
    sort_order: int


class OptionGroupOut(BaseModel):
    id: uuid.UUID
    name: str
    min_select: int
    max_select: int
    required: bool
    sort_order: int
    options: list[OptionOut]


# ---------------------------------------------------------------------------
# Products


class ProductCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: uuid.UUID
    platform_category_id: uuid.UUID | None = None
    name: ProductName = Field(examples=["Classic Beef Burger"])
    description: ProductDescription | None = None
    price_santim: PriceSantim = Field(examples=[25000])
    image_keys: list[ObjectKey] = Field(
        default_factory=list,
        max_length=MAX_PRODUCT_IMAGES,
        description="object_keys of confirmed product_image uploads, in display order.",
    )
    icon_key: IconKey | None = Field(
        default=None, description="Shown when there is no photo; null picks one automatically."
    )
    is_available: bool = True
    stock_qty: StockQty | None = None
    requires_prescription: bool = False
    is_active: bool = True
    sort_order: SortOrder = 0

    @model_validator(mode="after")
    def _unique_images(self) -> Self:
        if len(set(self.image_keys)) != len(self.image_keys):
            raise ValueError("image_keys must not repeat")
        return self


class ProductUpdateIn(_PartialIn):
    not_null_fields = (
        "section_id",
        "name",
        "price_santim",
        "image_keys",
        "is_available",
        "requires_prescription",
        "is_active",
        "sort_order",
    )

    section_id: uuid.UUID | None = None
    platform_category_id: uuid.UUID | None = Field(default=None, description="Null removes it.")
    name: ProductName | None = None
    description: ProductDescription | None = Field(default=None, description="Null removes it.")
    price_santim: PriceSantim | None = None
    image_keys: list[ObjectKey] | None = Field(
        default=None, max_length=MAX_PRODUCT_IMAGES, description="Replaces the whole list."
    )
    icon_key: IconKey | None = Field(
        default=None, description="Null goes back to the automatic icon."
    )
    is_available: bool | None = None
    stock_qty: StockQty | None = Field(default=None, description="Null stops stock tracking.")
    requires_prescription: bool | None = None
    is_active: bool | None = None
    sort_order: SortOrder | None = None

    @model_validator(mode="after")
    def _unique_images(self) -> Self:
        if self.image_keys is not None and len(set(self.image_keys)) != len(self.image_keys):
            raise ValueError("image_keys must not repeat")
        return self


class AvailabilityIn(_PartialIn):
    not_null_fields = ("is_available",)

    is_available: bool | None = None
    stock_qty: StockQty | None = Field(default=None, description="Null stops stock tracking.")

    @model_validator(mode="after")
    def _something_sent(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("send is_available, stock_qty or both")
        return self


class BulkAvailabilityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BULK_PRODUCTS)
    is_available: bool

    @model_validator(mode="after")
    def _unique(self) -> Self:
        if len(set(self.product_ids)) != len(self.product_ids):
            raise ValueError("product_ids must not repeat")
        return self


class BulkAvailabilityOut(BaseModel):
    product_ids: list[uuid.UUID]
    is_available: bool


class ProductOut(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    section_id: uuid.UUID
    platform_category_id: uuid.UUID | None
    name: str
    description: str | None
    price_santim: int
    image_keys: list[str]
    image_urls: list[str]
    thumbnail_url: str | None = Field(
        description="The first photo, small, for lists; the photo itself if it has no small copy."
    )
    icon_key: IconKey = Field(description="Icon to show when the product has no photo.")
    suggested_icon_key: IconKey = Field(
        description="The automatic icon, from the name, section and category."
    )
    icon_is_auto: bool = Field(
        description="True: icon_key is the automatic one; false: the merchant chose it."
    )
    is_available: bool
    stock_qty: int | None
    requires_prescription: bool
    is_active: bool
    sort_order: int
    option_groups: list[OptionGroupOut] = Field(description="By sort_order, with every option.")
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Product import (a CSV file the client has parsed)


class ProductImportRowIn(BaseModel):
    """One product. ``section`` is a section name: an existing one (any case) or a new one."""

    model_config = ConfigDict(extra="forbid")

    section: SectionName = Field(examples=["Burgers"])
    name: ProductName
    description: ProductDescription | None = None
    price_santim: PriceSantim
    stock_qty: StockQty | None = None
    is_available: bool = True
    requires_prescription: bool = False
    platform_category: CategorySlug | None = Field(
        default=None, description="Slug of an active category for this kind of merchant."
    )
    sort_order: SortOrder = 0


class ProductImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[ProductImportRowIn] = Field(min_length=1, max_length=MAX_IMPORT_ROWS)


class ProductImportOut(BaseModel):
    created_count: int
    product_ids: list[uuid.UUID] = Field(description="In the order of the rows.")
    sections_created: list[SectionOut]
