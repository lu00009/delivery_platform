"""add platform settings and delivery zones

Revision ID: ee54e9c85f6e
Revises: f919e8b0041f
Create Date: 2026-12-11 12:13:05.682623+00:00

Expand-only: two new tables that the previous release never reads.
``platform_settings`` gets version 1 with the launch defaults, so the
settings always exist. No delivery zone is created: admins draw them.
"""

import uuid
from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

revision: str = "ee54e9c85f6e"
down_revision: str | None = "f919e8b0041f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A fixed UUIDv7, so every database has the same id for version 1.
INITIAL_SETTINGS_ID = uuid.UUID("01a26505-8b5b-767c-9970-ae917e788f36")
INITIAL_SETTINGS = {
    "id": INITIAL_SETTINGS_ID,
    "version": 1,
    "created_by_user_id": None,
    "commission_rate_bps": 1000,
    "delivery_base_fee_santim": 4000,
    "delivery_base_km": Decimal("2.0"),
    "delivery_per_km_santim": 1000,
    "delivery_max_fee_santim": 20000,
    "service_fee_santim": 0,
    "courier_share_bps": 8000,
    "merchant_accept_timeout_sec": 300,
    "courier_offer_timeout_sec": 45,
    "max_delivery_distance_km": Decimal("15"),
    "min_order_santim": 5000,
    "allow_prescription_products": False,
}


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
    op.create_table(
        "delivery_zones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "polygon",
            Geography(geometry_type="POLYGON", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delivery_zones")),
        sa.UniqueConstraint("name", name=op.f("uq_delivery_zones_name")),
    )
    op.create_index(
        "ix_delivery_zones_polygon", "delivery_zones", ["polygon"], postgresql_using="gist"
    )

    settings = op.create_table(
        "platform_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("commission_rate_bps", sa.Integer(), nullable=False),
        sa.Column("delivery_base_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("delivery_base_km", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("delivery_per_km_santim", sa.BigInteger(), nullable=False),
        sa.Column("delivery_max_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("service_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("courier_share_bps", sa.Integer(), nullable=False),
        sa.Column("merchant_accept_timeout_sec", sa.Integer(), nullable=False),
        sa.Column("courier_offer_timeout_sec", sa.Integer(), nullable=False),
        sa.Column("max_delivery_distance_km", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("min_order_santim", sa.BigInteger(), nullable=False),
        sa.Column("allow_prescription_products", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "commission_rate_bps BETWEEN 0 AND 5000",
            name=op.f("ck_platform_settings_commission_rate_bps_range"),
        ),
        sa.CheckConstraint(
            "courier_offer_timeout_sec BETWEEN 10 AND 600",
            name=op.f("ck_platform_settings_courier_offer_timeout_sec_range"),
        ),
        sa.CheckConstraint(
            "courier_share_bps BETWEEN 0 AND 10000",
            name=op.f("ck_platform_settings_courier_share_bps_range"),
        ),
        sa.CheckConstraint(
            "delivery_base_fee_santim BETWEEN 0 AND 100000",
            name=op.f("ck_platform_settings_delivery_base_fee_santim_range"),
        ),
        sa.CheckConstraint(
            "delivery_base_km BETWEEN 0 AND 50",
            name=op.f("ck_platform_settings_delivery_base_km_range"),
        ),
        sa.CheckConstraint(
            "delivery_max_fee_santim BETWEEN delivery_base_fee_santim AND 100000",
            name=op.f("ck_platform_settings_delivery_max_fee_santim_range"),
        ),
        sa.CheckConstraint(
            "delivery_per_km_santim BETWEEN 0 AND 100000",
            name=op.f("ck_platform_settings_delivery_per_km_santim_range"),
        ),
        sa.CheckConstraint(
            "max_delivery_distance_km > 0 AND max_delivery_distance_km <= 100",
            name=op.f("ck_platform_settings_max_delivery_distance_km_range"),
        ),
        sa.CheckConstraint(
            "merchant_accept_timeout_sec BETWEEN 30 AND 3600",
            name=op.f("ck_platform_settings_merchant_accept_timeout_sec_range"),
        ),
        sa.CheckConstraint(
            "min_order_santim BETWEEN 0 AND 1000000",
            name=op.f("ck_platform_settings_min_order_santim_range"),
        ),
        sa.CheckConstraint(
            "service_fee_santim BETWEEN 0 AND 100000",
            name=op.f("ck_platform_settings_service_fee_santim_range"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_platform_settings_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_platform_settings_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_settings")),
        sa.UniqueConstraint("version", name=op.f("uq_platform_settings_version")),
    )
    op.bulk_insert(settings, [INITIAL_SETTINGS])


def downgrade() -> None:
    op.drop_table("platform_settings")
    op.drop_index("ix_delivery_zones_polygon", table_name="delivery_zones")
    op.drop_table("delivery_zones")
