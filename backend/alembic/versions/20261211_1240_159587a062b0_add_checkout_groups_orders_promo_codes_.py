"""add checkout groups, orders, promo codes and idempotency keys

Revision ID: 159587a062b0
Revises: eafd1c94d46a
Create Date: 2026-12-11 12:40:14.750491+00:00

Expand-only: five new tables and four enum types that the previous release
never reads.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "159587a062b0"
down_revision: str | None = "eafd1c94d46a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "promo_codes",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column(
            "discount_type", sa.Enum("percent", "fixed", name="discount_type"), nullable=False
        ),
        sa.Column("discount_value", sa.BigInteger(), nullable=False),
        sa.Column("max_discount_santim", sa.BigInteger(), nullable=True),
        sa.Column("min_subtotal_santim", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column("per_user_limit", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.CheckConstraint(
            "(discount_type = 'percent' AND discount_value BETWEEN 1 AND 10000) OR "
            "(discount_type = 'fixed' AND discount_value BETWEEN 1 AND 10000000)",
            name=op.f("ck_promo_codes_discount_value_range"),
        ),
        sa.CheckConstraint("code ~ '^[A-Z0-9_-]+$'", name=op.f("ck_promo_codes_code_format")),
        sa.CheckConstraint(
            "char_length(code) BETWEEN 3 AND 32", name=op.f("ck_promo_codes_code_length")
        ),
        sa.CheckConstraint(
            "max_discount_santim IS NULL OR max_discount_santim BETWEEN 1 AND 10000000",
            name=op.f("ck_promo_codes_max_discount_santim_range"),
        ),
        sa.CheckConstraint(
            "min_subtotal_santim >= 0", name=op.f("ck_promo_codes_min_subtotal_santim_non_negative")
        ),
        sa.CheckConstraint(
            "per_user_limit IS NULL OR per_user_limit >= 1",
            name=op.f("ck_promo_codes_per_user_limit_positive"),
        ),
        sa.CheckConstraint(
            "usage_limit IS NULL OR usage_limit >= 1",
            name=op.f("ck_promo_codes_usage_limit_positive"),
        ),
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_to > valid_from", name=op.f("ck_promo_codes_valid_window")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_promo_codes")),
        sa.UniqueConstraint("code", name=op.f("uq_promo_codes_code")),
    )
    op.create_table(
        "checkout_groups",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending_payment", "cancelled", name="checkout_group_status"),
            nullable=False,
        ),
        sa.Column(
            "payment_method",
            sa.Enum("telebirr", "cbe_birr", "chapa", name="payment_method"),
            nullable=False,
        ),
        sa.Column("total_santim", sa.BigInteger(), nullable=False),
        sa.Column("promo_code_id", sa.Uuid(), nullable=True),
        sa.Column("discount_santim", sa.BigInteger(), server_default="0", nullable=False),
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
        sa.CheckConstraint(
            "discount_santim >= 0", name=op.f("ck_checkout_groups_discount_santim_non_negative")
        ),
        sa.CheckConstraint(
            "total_santim >= 0", name=op.f("ck_checkout_groups_total_santim_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["users.id"],
            name=op.f("fk_checkout_groups_customer_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["promo_code_id"],
            ["promo_codes.id"],
            name=op.f("fk_checkout_groups_promo_code_id_promo_codes"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_checkout_groups")),
    )
    op.create_index(
        "ix_checkout_groups_customer_id", "checkout_groups", ["customer_id"], unique=False
    )
    op.create_index(
        "ix_checkout_groups_promo_code_id_customer_id",
        "checkout_groups",
        ["promo_code_id", "customer_id"],
        unique=False,
    )
    op.create_table(
        "idempotency_keys",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.SmallInteger(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
            ["user_id"],
            ["users.id"],
            name=op.f("fk_idempotency_keys_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_keys")),
        sa.UniqueConstraint("user_id", "scope", "key", name=op.f("uq_idempotency_keys_user_id")),
    )
    op.create_index(
        "ix_idempotency_keys_expires_at", "idempotency_keys", ["expires_at"], unique=False
    )
    op.create_table(
        "orders",
        sa.Column("checkout_group_id", sa.Uuid(), nullable=False),
        sa.Column("short_code", sa.String(length=16), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status", sa.Enum("pending_payment", "cancelled", name="order_status"), nullable=False
        ),
        sa.Column(
            "delivery_location",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("delivery_address_text", sa.String(length=500), nullable=False),
        sa.Column("delivery_landmark", sa.String(length=200), nullable=True),
        sa.Column("delivery_instructions", sa.String(length=500), nullable=True),
        sa.Column("contact_phone", sa.String(length=16), nullable=False),
        sa.Column("delivery_distance_m", sa.Integer(), nullable=False),
        sa.Column("subtotal_santim", sa.BigInteger(), nullable=False),
        sa.Column("delivery_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("service_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("discount_santim", sa.BigInteger(), nullable=False),
        sa.Column("total_santim", sa.BigInteger(), nullable=False),
        sa.Column("commission_santim", sa.BigInteger(), nullable=False),
        sa.Column("courier_earning_santim", sa.BigInteger(), nullable=False),
        sa.Column("settings_version", sa.Integer(), nullable=False),
        sa.Column("merchant_prep_min", sa.SmallInteger(), nullable=False),
        sa.Column("delivery_otp_hash", sa.String(length=255), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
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
        sa.CheckConstraint(
            "contact_phone ~ '^\\+[1-9][0-9]{6,14}$'", name=op.f("ck_orders_contact_phone_e164")
        ),
        sa.CheckConstraint(
            "commission_santim >= 0", name=op.f("ck_orders_commission_santim_non_negative")
        ),
        sa.CheckConstraint(
            "courier_earning_santim >= 0",
            name=op.f("ck_orders_courier_earning_santim_non_negative"),
        ),
        sa.CheckConstraint(
            "delivery_distance_m >= 0", name=op.f("ck_orders_delivery_distance_m_non_negative")
        ),
        sa.CheckConstraint(
            "delivery_fee_santim >= 0", name=op.f("ck_orders_delivery_fee_santim_non_negative")
        ),
        sa.CheckConstraint(
            "discount_santim BETWEEN 0 AND subtotal_santim",
            name=op.f("ck_orders_discount_santim_range"),
        ),
        sa.CheckConstraint(
            "merchant_prep_min >= 1", name=op.f("ck_orders_merchant_prep_min_positive")
        ),
        sa.CheckConstraint(
            "service_fee_santim >= 0", name=op.f("ck_orders_service_fee_santim_non_negative")
        ),
        sa.CheckConstraint("subtotal_santim > 0", name=op.f("ck_orders_subtotal_santim_positive")),
        sa.CheckConstraint(
            "total_santim = subtotal_santim + delivery_fee_santim + service_fee_santim "
            "- discount_santim",
            name=op.f("ck_orders_total_santim_sum"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_orders_version_positive")),
        sa.ForeignKeyConstraint(
            ["checkout_group_id"],
            ["checkout_groups.id"],
            name=op.f("fk_orders_checkout_group_id_checkout_groups"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            name=op.f("fk_orders_courier_id_couriers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["users.id"],
            name=op.f("fk_orders_customer_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_orders_merchant_id_merchants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("short_code", name=op.f("uq_orders_short_code")),
    )
    op.create_index("ix_orders_checkout_group_id", "orders", ["checkout_group_id"], unique=False)
    op.create_index("ix_orders_courier_id", "orders", ["courier_id"], unique=False)
    op.create_index(
        "ix_orders_customer_id_created_at", "orders", ["customer_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_orders_merchant_id_status", "orders", ["merchant_id", "status"], unique=False
    )
    op.create_table(
        "order_items",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("product_name", sa.String(length=150), nullable=False),
        sa.Column("unit_price_santim", sa.BigInteger(), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("quantity", sa.SmallInteger(), nullable=False),
        sa.Column("line_total_santim", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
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
        sa.CheckConstraint(
            "line_total_santim = unit_price_santim * quantity",
            name=op.f("ck_order_items_line_total_santim_product"),
        ),
        sa.CheckConstraint("quantity >= 1", name=op.f("ck_order_items_quantity_positive")),
        sa.CheckConstraint(
            "unit_price_santim > 0", name=op.f("ck_order_items_unit_price_santim_positive")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_order_items_product_id_products"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"], unique=False)
    op.create_index("ix_order_items_product_id", "order_items", ["product_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_order_items_product_id", table_name="order_items")
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_orders_merchant_id_status", table_name="orders")
    op.drop_index("ix_orders_customer_id_created_at", table_name="orders")
    op.drop_index("ix_orders_courier_id", table_name="orders")
    op.drop_index("ix_orders_checkout_group_id", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_idempotency_keys_expires_at", table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
    op.drop_index("ix_checkout_groups_promo_code_id_customer_id", table_name="checkout_groups")
    op.drop_index("ix_checkout_groups_customer_id", table_name="checkout_groups")
    op.drop_table("checkout_groups")
    op.drop_table("promo_codes")
    # create_table created the enum types implicitly; drop_table leaves them.
    for name in ("order_status", "payment_method", "checkout_group_status", "discount_type"):
        op.execute(f"DROP TYPE IF EXISTS {name}")
