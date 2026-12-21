"""AdamaGo Send: parcel orders, their status history and parcel settings

Revision ID: e8b0d2f4a6c1
Revises: c3e5a7b9d1f2
Create Date: 2026-12-21 11:00:00+00:00

Expand-only, safe with the previous release:

- new tables ``parcel_orders`` and ``parcel_status_history`` and enums
  ``parcel_status`` and ``parcel_size``, unread by the previous release.
  The history reuses the existing ``order_actor_role`` enum.
- ``platform_settings`` gains the parcel settings as NOT NULL columns with
  server defaults (a constant default needs no table rewrite). Every
  existing version gets the defaults, ``parcels_enabled`` false. A version
  saved by the previous release after a rollback gets the defaults too.
- ``upload_purpose`` gains ``parcel_photo``, which the previous release
  never writes. Postgres cannot drop an enum value, so the downgrade keeps it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "e8b0d2f4a6c1"
down_revision: str | None = "c3e5a7b9d1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

E164 = r"^\+[1-9][0-9]{6,14}$"
MAX_FEE = 100_000
MAX_BASE_KM = 50
MAX_DISTANCE_KM = 100
MAX_BPS = 10_000
MAX_FREE_WAIT_MIN = 120
MAX_DECLARED_VALUE = 10_000_000

# size -> (base_fee_santim, base_km, per_km_santim, max_fee_santim)
SIZE_DEFAULTS = {
    "envelope": ("4000", "2.0", "1000", "20000"),
    "small": ("5000", "2.0", "1200", "25000"),
    "medium": ("7000", "2.0", "1500", "35000"),
    "large": ("10000", "2.0", "2000", "50000"),
}


def _settings_columns() -> list[tuple[str, sa.types.TypeEngine[object], str]]:
    km = sa.Numeric(precision=5, scale=2)
    columns: list[tuple[str, sa.types.TypeEngine[object], str]] = [
        ("parcels_enabled", sa.Boolean(), "false")
    ]
    for size, (base_fee, base_km, per_km, max_fee) in SIZE_DEFAULTS.items():
        columns += [
            (f"parcel_{size}_base_fee_santim", sa.BigInteger(), base_fee),
            (f"parcel_{size}_base_km", km, base_km),
            (f"parcel_{size}_per_km_santim", sa.BigInteger(), per_km),
            (f"parcel_{size}_max_fee_santim", sa.BigInteger(), max_fee),
        ]
    return [
        *columns,
        ("parcel_on_foot_max_km", km, "3.0"),
        ("parcel_free_wait_min", sa.Integer(), "10"),
        ("parcel_wait_fee_per_min_santim", sa.BigInteger(), "200"),
        ("parcel_cancellation_fee_santim", sa.BigInteger(), "3000"),
        ("parcel_return_fee_bps", sa.Integer(), "5000"),
        ("parcel_max_declared_value_santim", sa.BigInteger(), "500000"),
        ("parcel_courier_share_bps", sa.Integer(), "8000"),
    ]


def _settings_checks() -> list[tuple[str, str]]:
    checks: list[tuple[str, str]] = []
    for size in SIZE_DEFAULTS:
        p = f"parcel_{size}_"
        checks += [
            (f"{p}base_fee_santim_range", f"{p}base_fee_santim BETWEEN 0 AND {MAX_FEE}"),
            (f"{p}base_km_range", f"{p}base_km BETWEEN 0 AND {MAX_BASE_KM}"),
            (f"{p}per_km_santim_range", f"{p}per_km_santim BETWEEN 0 AND {MAX_FEE}"),
            (
                f"{p}max_fee_santim_range",
                f"{p}max_fee_santim BETWEEN {p}base_fee_santim AND {MAX_FEE}",
            ),
        ]
    return [
        *checks,
        ("parcel_on_foot_max_km_range", f"parcel_on_foot_max_km BETWEEN 0 AND {MAX_DISTANCE_KM}"),
        ("parcel_free_wait_min_range", f"parcel_free_wait_min BETWEEN 0 AND {MAX_FREE_WAIT_MIN}"),
        (
            "parcel_wait_fee_per_min_santim_range",
            f"parcel_wait_fee_per_min_santim BETWEEN 0 AND {MAX_FEE}",
        ),
        (
            "parcel_cancellation_fee_santim_range",
            f"parcel_cancellation_fee_santim BETWEEN 0 AND {MAX_FEE}",
        ),
        ("parcel_return_fee_bps_range", f"parcel_return_fee_bps BETWEEN 0 AND {MAX_BPS}"),
        (
            "parcel_max_declared_value_santim_range",
            f"parcel_max_declared_value_santim BETWEEN 0 AND {MAX_DECLARED_VALUE}",
        ),
        ("parcel_courier_share_bps_range", f"parcel_courier_share_bps BETWEEN 0 AND {MAX_BPS}"),
    ]


parcel_status = postgresql.ENUM(
    "pending_payment",
    "searching_courier",
    "courier_assigned",
    "picked_up",
    "delivered",
    "returning",
    "returned",
    "cancelled",
    "failed",
    name="parcel_status",
    create_type=False,
)
parcel_size = postgresql.ENUM(
    "envelope", "small", "medium", "large", name="parcel_size", create_type=False
)
order_actor_role = postgresql.ENUM(
    "customer", "merchant", "courier", "admin", "system", name="order_actor_role", create_type=False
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


def _point() -> Geography:
    return Geography(geometry_type="POINT", srid=4326, spatial_index=False)


def upgrade() -> None:
    op.execute("ALTER TYPE upload_purpose ADD VALUE IF NOT EXISTS 'parcel_photo'")

    for name, type_, default in _settings_columns():
        op.add_column(
            "platform_settings",
            sa.Column(name, type_, server_default=sa.text(default), nullable=False),
        )
    for name, condition in _settings_checks():
        op.create_check_constraint(
            op.f(f"ck_platform_settings_{name}"), "platform_settings", condition
        )

    parcel_status.create(op.get_bind())
    parcel_size.create(op.get_bind())

    op.create_table(
        "parcel_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("short_code", sa.String(length=16), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=True),
        sa.Column("status", parcel_status, nullable=False),
        sa.Column("size", parcel_size, nullable=False),
        sa.Column("pickup_location", _point(), nullable=False),
        sa.Column("pickup_address_text", sa.String(length=500), nullable=False),
        sa.Column("pickup_landmark", sa.String(length=200), nullable=True),
        sa.Column("pickup_instructions", sa.String(length=500), nullable=True),
        sa.Column("pickup_contact_name", sa.String(length=100), nullable=False),
        sa.Column("pickup_contact_phone", sa.String(length=16), nullable=False),
        sa.Column("dropoff_location", _point(), nullable=False),
        sa.Column("dropoff_address_text", sa.String(length=500), nullable=False),
        sa.Column("dropoff_landmark", sa.String(length=200), nullable=True),
        sa.Column("dropoff_instructions", sa.String(length=500), nullable=True),
        sa.Column("dropoff_contact_name", sa.String(length=100), nullable=False),
        sa.Column("dropoff_contact_phone", sa.String(length=16), nullable=False),
        sa.Column("recipient_name", sa.String(length=100), nullable=False),
        sa.Column("recipient_phone", sa.String(length=16), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("declared_value_santim", sa.BigInteger(), nullable=False),
        sa.Column(
            "photo_keys",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("prohibited_items_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("distance_m", sa.Integer(), nullable=False),
        sa.Column("base_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("distance_fee_santim", sa.BigInteger(), nullable=False),
        sa.Column("total_santim", sa.BigInteger(), nullable=False),
        sa.Column("courier_earning_santim", sa.BigInteger(), nullable=False),
        sa.Column("commission_santim", sa.BigInteger(), nullable=False),
        sa.Column("settings_version", sa.Integer(), nullable=False),
        sa.Column("pickup_code_hash", sa.String(length=255), nullable=True),
        sa.Column("delivery_code_hash", sa.String(length=255), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            f"pickup_contact_phone ~ '{E164}'",
            name=op.f("ck_parcel_orders_pickup_contact_phone_e164"),
        ),
        sa.CheckConstraint(
            f"dropoff_contact_phone ~ '{E164}'",
            name=op.f("ck_parcel_orders_dropoff_contact_phone_e164"),
        ),
        sa.CheckConstraint(
            f"recipient_phone ~ '{E164}'", name=op.f("ck_parcel_orders_recipient_phone_e164")
        ),
        sa.CheckConstraint(
            "length(description) >= 1", name=op.f("ck_parcel_orders_description_not_empty")
        ),
        sa.CheckConstraint(
            "declared_value_santim >= 0",
            name=op.f("ck_parcel_orders_declared_value_santim_non_negative"),
        ),
        sa.CheckConstraint(
            "distance_m >= 0", name=op.f("ck_parcel_orders_distance_m_non_negative")
        ),
        sa.CheckConstraint(
            "base_fee_santim >= 0", name=op.f("ck_parcel_orders_base_fee_santim_non_negative")
        ),
        sa.CheckConstraint(
            "distance_fee_santim >= 0",
            name=op.f("ck_parcel_orders_distance_fee_santim_non_negative"),
        ),
        sa.CheckConstraint(
            "total_santim = base_fee_santim + distance_fee_santim",
            name=op.f("ck_parcel_orders_total_santim_sum"),
        ),
        sa.CheckConstraint(
            "courier_earning_santim >= 0",
            name=op.f("ck_parcel_orders_courier_earning_santim_non_negative"),
        ),
        sa.CheckConstraint(
            "commission_santim >= 0", name=op.f("ck_parcel_orders_commission_santim_non_negative")
        ),
        sa.CheckConstraint(
            "total_santim = courier_earning_santim + commission_santim",
            name=op.f("ck_parcel_orders_total_santim_split"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_parcel_orders_version_positive")),
        sa.ForeignKeyConstraint(
            ["sender_user_id"],
            ["users.id"],
            name=op.f("fk_parcel_orders_sender_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name=op.f("fk_parcel_orders_recipient_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parcel_orders")),
        sa.UniqueConstraint("short_code", name=op.f("uq_parcel_orders_short_code")),
    )
    op.create_index(
        "ix_parcel_orders_sender_user_id_created_at",
        "parcel_orders",
        ["sender_user_id", "created_at"],
    )
    op.create_index("ix_parcel_orders_recipient_user_id", "parcel_orders", ["recipient_user_id"])
    op.create_index("ix_parcel_orders_status_created_at", "parcel_orders", ["status", "created_at"])
    op.create_index("ix_parcel_orders_created_at", "parcel_orders", ["created_at"])

    op.create_table(
        "parcel_status_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", parcel_status, nullable=True),
        sa.Column("to_status", parcel_status, nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_role", order_actor_role, nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        *_timestamps(),
        sa.CheckConstraint(
            "(actor_role = 'system') = (actor_user_id IS NULL)",
            name=op.f("ck_parcel_status_history_actor_user_matches_role"),
        ),
        sa.ForeignKeyConstraint(
            ["parcel_id"],
            ["parcel_orders.id"],
            name=op.f("fk_parcel_status_history_parcel_id_parcel_orders"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_parcel_status_history_actor_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parcel_status_history")),
    )
    op.create_index(
        "ix_parcel_status_history_parcel_id_created_at",
        "parcel_status_history",
        ["parcel_id", "created_at"],
    )
    op.create_index(
        "ix_parcel_status_history_actor_user_id", "parcel_status_history", ["actor_user_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_parcel_status_history_actor_user_id", table_name="parcel_status_history")
    op.drop_index(
        "ix_parcel_status_history_parcel_id_created_at", table_name="parcel_status_history"
    )
    op.drop_table("parcel_status_history")
    op.drop_index("ix_parcel_orders_created_at", table_name="parcel_orders")
    op.drop_index("ix_parcel_orders_status_created_at", table_name="parcel_orders")
    op.drop_index("ix_parcel_orders_recipient_user_id", table_name="parcel_orders")
    op.drop_index("ix_parcel_orders_sender_user_id_created_at", table_name="parcel_orders")
    op.drop_table("parcel_orders")
    parcel_size.drop(op.get_bind())
    parcel_status.drop(op.get_bind())

    for name, _ in _settings_checks():
        op.drop_constraint(op.f(f"ck_platform_settings_{name}"), "platform_settings", type_="check")
    for name, _, _ in reversed(_settings_columns()):
        op.drop_column("platform_settings", name)
