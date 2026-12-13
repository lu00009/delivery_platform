"""add product catalog

Revision ID: f919e8b0041f
Revises: 0424ee2279d3
Create Date: 2026-12-11 11:45:04.486856+00:00

Expand-only: new tables, plus nullable or defaulted columns on merchants
(slug, rating_avg, rating_count) that the previous release never reads.
Existing merchants keep a null slug; they stay reachable by id.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f919e8b0041f"
down_revision: str | None = "0424ee2279d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SLUG_CHECK = "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'"
SEARCH_VECTOR_SQL = (
    "to_tsvector('simple'::regconfig, coalesce(name, '') || ' ' || coalesce(description, ''))"
)


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.add_column("merchants", sa.Column("slug", sa.String(length=80), nullable=True))
    op.add_column(
        "merchants", sa.Column("rating_avg", sa.Numeric(precision=3, scale=2), nullable=True)
    )
    op.add_column(
        "merchants",
        sa.Column("rating_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_unique_constraint(op.f("uq_merchants_slug"), "merchants", ["slug"])
    op.create_check_constraint(op.f("ck_merchants_slug_format"), "merchants", SLUG_CHECK)
    op.create_check_constraint(
        op.f("ck_merchants_rating_count_non_negative"), "merchants", "rating_count >= 0"
    )
    op.create_check_constraint(
        op.f("ck_merchants_rating_avg_range"),
        "merchants",
        "rating_avg IS NULL OR rating_avg BETWEEN 1 AND 5",
    )
    op.create_index(
        "ix_merchants_name_trgm",
        "merchants",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )

    op.create_table(
        "platform_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("name_am", sa.String(length=100), nullable=False),
        sa.Column("name_om", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column(
            "merchant_category",
            # The type already exists (merchants.category).
            postgresql.ENUM(
                "food", "grocery_shop", "pharmacy", name="merchant_category", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(SLUG_CHECK, name=op.f("ck_platform_categories_slug_format")),
        sa.CheckConstraint(
            "parent_id IS NULL OR parent_id <> id",
            name=op.f("ck_platform_categories_not_own_parent"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["platform_categories.id"],
            name=op.f("fk_platform_categories_parent_id_platform_categories"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_categories")),
        sa.UniqueConstraint("slug", name=op.f("uq_platform_categories_slug")),
    )
    op.create_index("ix_platform_categories_parent_id", "platform_categories", ["parent_id"])

    op.create_table(
        "merchant_menu_sections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_merchant_menu_sections_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchant_menu_sections")),
    )
    op.create_index(
        "ix_merchant_menu_sections_merchant_id", "merchant_menu_sections", ["merchant_id"]
    )

    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("platform_category_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=True),
        sa.Column("price_santim", sa.BigInteger(), nullable=False),
        sa.Column(
            "image_keys",
            postgresql.ARRAY(sa.String(length=200)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("is_available", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("stock_qty", sa.Integer(), nullable=True),
        sa.Column("requires_prescription", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH_VECTOR_SQL, persisted=True),
            nullable=False,
        ),
        *_timestamps(),
        sa.CheckConstraint("price_santim > 0", name=op.f("ck_products_price_positive")),
        sa.CheckConstraint(
            "stock_qty IS NULL OR stock_qty >= 0", name=op.f("ck_products_stock_qty_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_products_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["platform_category_id"],
            ["platform_categories.id"],
            name=op.f("fk_products_platform_category_id_platform_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["merchant_menu_sections.id"],
            name=op.f("fk_products_section_id_merchant_menu_sections"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )
    op.create_index(
        "ix_products_merchant_id_is_available", "products", ["merchant_id", "is_available"]
    )
    op.create_index("ix_products_section_id", "products", ["section_id"])
    op.create_index("ix_products_platform_category_id", "products", ["platform_category_id"])
    op.create_index(
        "ix_products_name_trgm",
        "products",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_products_search_vector", "products", ["search_vector"], postgresql_using="gin"
    )

    op.create_table(
        "product_option_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("min_select", sa.SmallInteger(), nullable=False),
        sa.Column("max_select", sa.SmallInteger(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "min_select >= 0", name=op.f("ck_product_option_groups_min_select_non_negative")
        ),
        sa.CheckConstraint(
            "max_select >= 1", name=op.f("ck_product_option_groups_max_select_positive")
        ),
        sa.CheckConstraint(
            "min_select <= max_select", name=op.f("ck_product_option_groups_min_not_above_max")
        ),
        sa.CheckConstraint(
            "required = (min_select >= 1)",
            name=op.f("ck_product_option_groups_required_matches_min"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_option_groups_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_option_groups")),
    )
    op.create_index("ix_product_option_groups_product_id", "product_option_groups", ["product_id"])

    op.create_table(
        "product_options",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("price_delta_santim", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("is_available", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "price_delta_santim >= 0", name=op.f("ck_product_options_price_delta_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["product_option_groups.id"],
            name=op.f("fk_product_options_group_id_product_option_groups"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_options")),
    )
    op.create_index("ix_product_options_group_id", "product_options", ["group_id"])


def downgrade() -> None:
    op.drop_table("product_options")
    op.drop_table("product_option_groups")
    op.drop_table("products")
    op.drop_table("merchant_menu_sections")
    # merchant_category belongs to merchants, so it stays.
    op.drop_table("platform_categories")
    op.drop_index("ix_merchants_name_trgm", table_name="merchants")
    op.drop_constraint(op.f("ck_merchants_rating_avg_range"), "merchants", type_="check")
    op.drop_constraint(op.f("ck_merchants_rating_count_non_negative"), "merchants", type_="check")
    op.drop_constraint(op.f("ck_merchants_slug_format"), "merchants", type_="check")
    op.drop_constraint(op.f("uq_merchants_slug"), "merchants", type_="unique")
    op.drop_column("merchants", "rating_count")
    op.drop_column("merchants", "rating_avg")
    op.drop_column("merchants", "slug")
