"""add couriers and courier documents

Revision ID: 0424ee2279d3
Revises: f74dd1512f8d
Create Date: 2026-12-11 11:27:21.606877+00:00

Expand-only: new tables that the previous release never reads.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

revision: str = "0424ee2279d3"
down_revision: str | None = "f74dd1512f8d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUM_TYPES = (
    "vehicle_type",
    "courier_status",
    "courier_document_type",
    "courier_document_status",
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
    op.create_table(
        "couriers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("national_id_number", sa.String(length=50), nullable=True),
        sa.Column(
            "vehicle_type",
            sa.Enum("bicycle", "motorbike", "car", "on_foot", name="vehicle_type"),
            nullable=False,
        ),
        sa.Column("plate_number", sa.String(length=20), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "draft", "submitted", "approved", "rejected", "suspended", name="courier_status"
            ),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.String(length=1000), nullable=True),
        sa.Column("is_online", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "last_location",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=True,
        ),
        sa.Column("last_location_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_order_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rating_avg", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("rating_count", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "NOT is_online OR status = 'approved'",
            name=op.f("ck_couriers_online_only_when_approved"),
        ),
        sa.CheckConstraint(
            "plate_number IS NULL OR vehicle_type IN ('motorbike', 'car')",
            name=op.f("ck_couriers_plate_number_motor_only"),
        ),
        sa.CheckConstraint(
            "current_order_count >= 0", name=op.f("ck_couriers_current_order_count_non_negative")
        ),
        sa.CheckConstraint(
            "rating_avg IS NULL OR rating_avg BETWEEN 1 AND 5",
            name=op.f("ck_couriers_rating_avg_range"),
        ),
        sa.CheckConstraint("rating_count >= 0", name=op.f("ck_couriers_rating_count_non_negative")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_couriers_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_couriers")),
        sa.UniqueConstraint("user_id", name=op.f("uq_couriers_user_id")),
    )
    op.create_index("ix_couriers_status", "couriers", ["status"])
    op.create_index(
        "ix_couriers_last_location", "couriers", ["last_location"], postgresql_using="gist"
    )

    op.create_table(
        "courier_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "id_card",
                "driving_license",
                "vehicle_registration",
                "photo",
                name="courier_document_type",
            ),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "verified", name="courier_document_status"),
            server_default="pending",
            nullable=False,
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            name=op.f("fk_courier_documents_courier_id_couriers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courier_documents")),
        sa.UniqueConstraint("object_key", name=op.f("uq_courier_documents_object_key")),
    )
    op.create_index(op.f("ix_courier_documents_courier_id"), "courier_documents", ["courier_id"])


def downgrade() -> None:
    op.drop_table("courier_documents")
    op.drop_table("couriers")
    # create_table created the enum types implicitly; drop_table leaves them.
    for name in ENUM_TYPES:
        op.execute(f"DROP TYPE IF EXISTS {name}")
