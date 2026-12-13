"""create users table

Revision ID: 24eef7b0da29
Revises: 35a1752967cc
Create Date: 2026-12-10 11:26:00.943918+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "24eef7b0da29"
down_revision: str | None = "35a1752967cc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUM_TYPES = ("user_role", "user_status", "language")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=True),
        sa.Column("email", postgresql.CITEXT(), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "customer",
                "merchant_owner",
                "merchant_staff",
                "courier",
                "admin",
                name="user_role",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("active", "suspended", "deleted", name="user_status"),
            server_default="active",
            nullable=False,
        ),
        sa.Column(
            "preferred_language",
            sa.Enum("en", "am", "om", name="language"),
            server_default="en",
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
            "password_hash IS NULL OR role = 'admin'",
            name=op.f("ck_users_password_hash_admin_only"),
        ),
        sa.CheckConstraint("phone ~ '^\\+[1-9][0-9]{6,14}$'", name=op.f("ck_users_phone_e164")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        sa.UniqueConstraint("phone", name=op.f("uq_users_phone")),
    )


def downgrade() -> None:
    op.drop_table("users")
    # create_table created the enum types implicitly; drop_table leaves them.
    for name in ENUM_TYPES:
        op.execute(f"DROP TYPE IF EXISTS {name}")
