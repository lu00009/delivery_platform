"""merchant category settings

Revision ID: f6b8d0e2a4c5
Revises: e5a7c9d1f3b4
Create Date: 2026-12-21 12:00:00+00:00

Expand-only, safe with the previous release: a new
``merchant_category_settings`` table, unread by the previous release. It
starts empty, and a category without a row is on, so nothing changes until an
admin switches a category off.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f6b8d0e2a4c5"
down_revision: str | None = "e5a7c9d1f3b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "merchant_category_settings",
        sa.Column(
            "category",
            postgresql.ENUM(name="merchant_category", create_type=False),
            nullable=False,
        ),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchant_category_settings")),
        sa.UniqueConstraint("category", name=op.f("uq_merchant_category_settings_category")),
    )


def downgrade() -> None:
    op.drop_table("merchant_category_settings")
