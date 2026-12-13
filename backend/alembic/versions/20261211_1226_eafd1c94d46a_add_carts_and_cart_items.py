"""add carts and cart items

Revision ID: eafd1c94d46a
Revises: ee54e9c85f6e
Create Date: 2026-12-11 12:26:02.256274+00:00

Expand-only: two new tables and one enum type that the previous release
never reads.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "eafd1c94d46a"
down_revision: str | None = "ee54e9c85f6e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "carts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("active", "checked_out", name="cart_status"),
            server_default="active",
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_carts_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_carts")),
    )
    op.create_index("ix_carts_user_id", "carts", ["user_id"], unique=False)
    op.create_index(
        "uq_carts_user_id_active",
        "carts",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "cart_items",
        sa.Column("cart_id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.SmallInteger(), nullable=False),
        sa.Column(
            "option_ids",
            postgresql.ARRAY(sa.Uuid()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("unit_price_snapshot_santim", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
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
        sa.CheckConstraint("char_length(note) <= 200", name=op.f("ck_cart_items_note_length")),
        sa.CheckConstraint("quantity BETWEEN 1 AND 50", name=op.f("ck_cart_items_quantity_range")),
        sa.CheckConstraint(
            "unit_price_snapshot_santim > 0", name=op.f("ck_cart_items_unit_price_positive")
        ),
        sa.ForeignKeyConstraint(
            ["cart_id"], ["carts.id"], name=op.f("fk_cart_items_cart_id_carts"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_cart_items_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_cart_items_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cart_items")),
    )
    op.create_index(
        "ix_cart_items_cart_id_merchant_id", "cart_items", ["cart_id", "merchant_id"], unique=False
    )
    op.create_index("ix_cart_items_merchant_id", "cart_items", ["merchant_id"], unique=False)
    op.create_index("ix_cart_items_product_id", "cart_items", ["product_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cart_items_product_id", table_name="cart_items")
    op.drop_index("ix_cart_items_merchant_id", table_name="cart_items")
    op.drop_index("ix_cart_items_cart_id_merchant_id", table_name="cart_items")
    op.drop_table("cart_items")
    op.drop_index(
        "uq_carts_user_id_active", table_name="carts", postgresql_where=sa.text("status = 'active'")
    )
    op.drop_index("ix_carts_user_id", table_name="carts")
    op.drop_table("carts")
    # create_table created the enum type implicitly; drop_table leaves it.
    op.execute("DROP TYPE IF EXISTS cart_status")
