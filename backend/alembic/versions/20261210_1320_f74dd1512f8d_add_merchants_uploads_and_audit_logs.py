"""add merchants, uploads and audit logs

Revision ID: f74dd1512f8d
Revises: 0b460a0d7f82
Create Date: 2026-12-10 13:20:46.993719+00:00

Expand-only: new tables that the previous release never reads.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "f74dd1512f8d"
down_revision: str | None = "0b460a0d7f82"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUM_TYPES = (
    "merchant_category",
    "merchant_status",
    "merchant_document_type",
    "merchant_document_status",
    "merchant_staff_role",
    "upload_purpose",
    "upload_status",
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
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index(
        "ix_audit_logs_entity_type_entity_id", "audit_logs", ["entity_type", "entity_id"]
    )

    op.create_table(
        "uploads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "purpose",
            sa.Enum(
                "merchant_doc",
                "courier_doc",
                "product_image",
                "merchant_logo",
                name="upload_purpose",
            ),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "confirmed", name="upload_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_uploads_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uploads")),
        sa.UniqueConstraint("object_key", name=op.f("uq_uploads_object_key")),
    )
    op.create_index(op.f("ix_uploads_owner_user_id"), "uploads", ["owner_user_id"])

    op.create_table(
        "merchants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "category",
            sa.Enum("food", "grocery_shop", "pharmacy", name="merchant_category"),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=1000), nullable=True),
        sa.Column("phone", sa.String(length=16), nullable=True),
        sa.Column(
            "location",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=True,
        ),
        sa.Column("address_text", sa.String(length=500), nullable=True),
        sa.Column("logo_key", sa.String(length=200), nullable=True),
        sa.Column("cover_key", sa.String(length=200), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "draft", "submitted", "approved", "rejected", "suspended", name="merchant_status"
            ),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.String(length=1000), nullable=True),
        sa.Column("is_open", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("prep_time_default_min", sa.SmallInteger(), server_default="20", nullable=False),
        sa.Column("commission_rate_bps", sa.SmallInteger(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("phone ~ '^\\+[1-9][0-9]{6,14}$'", name=op.f("ck_merchants_phone_e164")),
        sa.CheckConstraint(
            "commission_rate_bps BETWEEN 0 AND 10000",
            name=op.f("ck_merchants_commission_rate_bps_range"),
        ),
        sa.CheckConstraint(
            "prep_time_default_min BETWEEN 1 AND 240", name=op.f("ck_merchants_prep_time_range")
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_merchants_owner_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchants")),
    )
    op.create_index("ix_merchants_owner_user_id", "merchants", ["owner_user_id"])
    op.create_index("ix_merchants_status", "merchants", ["status"])
    op.create_index("ix_merchants_location", "merchants", ["location"], postgresql_using="gist")

    op.create_table(
        "merchant_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "business_license",
                "tin_certificate",
                "pharmacy_license",
                "id_card",
                name="merchant_document_type",
            ),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "verified", name="merchant_document_status"),
            server_default="pending",
            nullable=False,
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_merchant_documents_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchant_documents")),
        sa.UniqueConstraint("object_key", name=op.f("uq_merchant_documents_object_key")),
    )
    op.create_index(
        op.f("ix_merchant_documents_merchant_id"), "merchant_documents", ["merchant_id"]
    )

    op.create_table(
        "merchant_hours",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("opens_at", sa.Time(), nullable=True),
        sa.Column("closes_at", sa.Time(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), server_default="false", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "(is_closed AND opens_at IS NULL AND closes_at IS NULL) OR "
            "(NOT is_closed AND opens_at IS NOT NULL AND closes_at IS NOT NULL "
            "AND opens_at <> closes_at)",
            name=op.f("ck_merchant_hours_open_or_closed"),
        ),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name=op.f("ck_merchant_hours_weekday_range")),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_merchant_hours_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchant_hours")),
        sa.UniqueConstraint("merchant_id", "weekday", name=op.f("uq_merchant_hours_merchant_id")),
    )

    op.create_table(
        "merchant_staff",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Enum("owner", "staff", name="merchant_staff_role"), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_merchant_staff_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_merchant_staff_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchant_staff")),
        sa.UniqueConstraint("merchant_id", "user_id", name=op.f("uq_merchant_staff_merchant_id")),
    )
    op.create_index(op.f("ix_merchant_staff_user_id"), "merchant_staff", ["user_id"])


def downgrade() -> None:
    op.drop_table("merchant_staff")
    op.drop_table("merchant_hours")
    op.drop_table("merchant_documents")
    op.drop_table("merchants")
    op.drop_table("uploads")
    op.drop_table("audit_logs")
    # create_table created the enum types implicitly; drop_table leaves them.
    for name in ENUM_TYPES:
        op.execute(f"DROP TYPE IF EXISTS {name}")
