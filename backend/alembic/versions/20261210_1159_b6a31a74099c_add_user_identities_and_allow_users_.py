"""add user identities and allow users without phone

Revision ID: b6a31a74099c
Revises: 35e2660c7a72
Create Date: 2026-12-10 11:59:26.320897+00:00

Expand-only: a new table and a relaxed NOT NULL. The previous release never
writes NULL phones and ignores the new table, so it keeps working.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b6a31a74099c"
down_revision: str | None = "35e2660c7a72"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_identities",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Enum("phone", "google", name="identity_provider"), nullable=False),
        sa.Column("provider_subject", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("email_verified", sa.Boolean(), server_default="false", nullable=False),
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
            name=op.f("fk_user_identities_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_identities")),
        sa.UniqueConstraint(
            "provider", "provider_subject", name=op.f("uq_user_identities_provider_subject")
        ),
        sa.UniqueConstraint(
            "user_id", "provider", name=op.f("uq_user_identities_user_id_provider")
        ),
    )
    # Users who sign up with Google have no phone until they verify one.
    op.alter_column("users", "phone", existing_type=sa.VARCHAR(length=16), nullable=True)


def downgrade() -> None:
    # Fails while any user has no phone: those accounts must get a phone or be
    # removed by hand first. Rows are never deleted silently here.
    op.alter_column("users", "phone", existing_type=sa.VARCHAR(length=16), nullable=False)
    op.drop_table("user_identities")
    op.execute("DROP TYPE IF EXISTS identity_provider")
