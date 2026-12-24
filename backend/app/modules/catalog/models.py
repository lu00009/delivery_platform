import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.catalog.icons import ICON_KEY_MAX_LENGTH, IconKey
from app.modules.merchants.models import SLUG_PATTERN, MerchantCategory
from app.modules.uploads.models import OBJECT_KEY_MAX_LENGTH

CATEGORY_NAME_MAX_LENGTH = 100
CATEGORY_SLUG_MAX_LENGTH = 100
SECTION_NAME_MAX_LENGTH = 100
PRODUCT_NAME_MAX_LENGTH = 150
PRODUCT_DESCRIPTION_MAX_LENGTH = 1000
OPTION_NAME_MAX_LENGTH = 100

# Product names and descriptions are in English, Amharic or Afaan Oromo, so the
# full-text configuration is 'simple' (no stemming, no stop words).
PRODUCT_SEARCH_VECTOR_SQL = (
    "to_tsvector('simple'::regconfig, coalesce(name, '') || ' ' || coalesce(description, ''))"
)

# Stored as text, not a PostgreSQL enum, so a new icon needs no migration.
ICON_KEY_TYPE = Enum(
    IconKey,
    native_enum=False,
    create_constraint=False,
    length=ICON_KEY_MAX_LENGTH,
    values_callable=lambda members: [m.value for m in members],
)


class PlatformCategory(IdTimestampMixin, Base):
    """An admin-managed product category, e.g. Food > Burgers.

    A tree: ``parent_id`` points at the parent, null for a root. Every node of
    a tree belongs to one merchant category (food, grocery_shop, pharmacy).
    """

    __tablename__ = "platform_categories"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_format"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
        Index("ix_platform_categories_parent_id", "parent_id"),
    )

    # RESTRICT: a category with children cannot be deleted.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_categories.id", ondelete="RESTRICT")
    )
    name_en: Mapped[str] = mapped_column(String(CATEGORY_NAME_MAX_LENGTH))
    name_am: Mapped[str] = mapped_column(String(CATEGORY_NAME_MAX_LENGTH))
    name_om: Mapped[str] = mapped_column(String(CATEGORY_NAME_MAX_LENGTH))
    slug: Mapped[str] = mapped_column(String(CATEGORY_SLUG_MAX_LENGTH), unique=True)
    # The merchant_category enum type the merchants table already uses.
    merchant_category: Mapped[MerchantCategory] = mapped_column(
        Enum(
            MerchantCategory,
            name="merchant_category",
            values_callable=lambda members: [m.value for m in members],
        )
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The service gives every active category one; null only on rows the
    # release before icons wrote, and on inactive categories.
    icon_key: Mapped[IconKey | None] = mapped_column(ICON_KEY_TYPE)


class MenuSection(IdTimestampMixin, Base):
    """A merchant's own grouping of products, e.g. "Breakfast"."""

    __tablename__ = "merchant_menu_sections"
    __table_args__ = (Index("ix_merchant_menu_sections_merchant_id", "merchant_id"),)

    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(SECTION_NAME_MAX_LENGTH))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Product(IdTimestampMixin, Base):
    """Something a merchant sells.

    Customers see a product only when it is active, available, in stock
    (``stock_qty`` null or above 0) and its merchant is approved. Products that
    require a prescription stay hidden unless the platform enables them.
    """

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price_santim > 0", name="price_positive"),
        CheckConstraint("stock_qty IS NULL OR stock_qty >= 0", name="stock_qty_non_negative"),
        Index("ix_products_merchant_id_is_available", "merchant_id", "is_available"),
        Index("ix_products_section_id", "section_id"),
        # The public menu's keyset pagination, per section and per merchant.
        Index("ix_products_section_menu_order", "section_id", "sort_order", "name", "id"),
        Index("ix_products_merchant_menu_order", "merchant_id", "sort_order", "name", "id"),
        Index("ix_products_platform_category_id", "platform_category_id"),
        Index(
            "ix_products_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index("ix_products_search_vector", "search_vector", postgresql_using="gin"),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"))
    # RESTRICT: a section with products cannot be deleted.
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("merchant_menu_sections.id", ondelete="RESTRICT")
    )
    # RESTRICT: a category used by products cannot be deleted.
    platform_category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_categories.id", ondelete="RESTRICT")
    )
    name: Mapped[str] = mapped_column(String(PRODUCT_NAME_MAX_LENGTH))
    description: Mapped[str | None] = mapped_column(String(PRODUCT_DESCRIPTION_MAX_LENGTH))
    # Integer santim (1 ETB = 100 santim).
    price_santim: Mapped[int] = mapped_column(BigInteger)
    # Keys of confirmed product_image uploads (public bucket), in display order.
    image_keys: Mapped[list[str]] = mapped_column(
        ARRAY(String(OBJECT_KEY_MAX_LENGTH)), default=list, server_default=text("'{}'")
    )
    # The merchant's own choice; null: chosen automatically (see icons.py).
    icon_key: Mapped[IconKey | None] = mapped_column(ICON_KEY_TYPE)
    is_available: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Null: stock is not tracked.
    stock_qty: Mapped[int | None] = mapped_column(Integer)
    requires_prescription: Mapped[bool] = mapped_column(default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Maintained by PostgreSQL from name and description.
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(PRODUCT_SEARCH_VECTOR_SQL, persisted=True), deferred=True
    )


class ProductOptionGroup(IdTimestampMixin, Base):
    """A choice on a product, e.g. "Size" (pick exactly 1) or "Extras" (pick 0 to 3).

    ``required`` is true exactly when ``min_select`` is at least 1.
    """

    __tablename__ = "product_option_groups"
    __table_args__ = (
        CheckConstraint("min_select >= 0", name="min_select_non_negative"),
        CheckConstraint("max_select >= 1", name="max_select_positive"),
        CheckConstraint("min_select <= max_select", name="min_not_above_max"),
        CheckConstraint("required = (min_select >= 1)", name="required_matches_min"),
        Index("ix_product_option_groups_product_id", "product_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(OPTION_NAME_MAX_LENGTH))
    min_select: Mapped[int] = mapped_column(SmallInteger)
    max_select: Mapped[int] = mapped_column(SmallInteger)
    required: Mapped[bool]
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProductOption(IdTimestampMixin, Base):
    """One choice in an option group, e.g. "Large" for +20.00 ETB."""

    __tablename__ = "product_options"
    __table_args__ = (
        CheckConstraint("price_delta_santim >= 0", name="price_delta_non_negative"),
        Index("ix_product_options_group_id", "group_id"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_option_groups.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(OPTION_NAME_MAX_LENGTH))
    # Added to the product price, integer santim.
    price_delta_santim: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    is_available: Mapped[bool] = mapped_column(default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
