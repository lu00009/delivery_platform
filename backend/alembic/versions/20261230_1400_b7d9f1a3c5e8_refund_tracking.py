"""refund tracking: when it was sent, and the provider's own status

Revision ID: b7d9f1a3c5e8
Revises: b4d6f8a0c2e3
Create Date: 2026-12-30 14:00:00+00:00

Expand-only: nullable columns the previous release never reads or writes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d9f1a3c5e8"
down_revision: str | None = "b4d6f8a0c2e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("refunds", sa.Column("provider_status", sa.String(length=32), nullable=True))
    op.add_column("refunds", sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "refunds", sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("refunds", "last_checked_at")
    op.drop_column("refunds", "sent_at")
    op.drop_column("refunds", "provider_status")
