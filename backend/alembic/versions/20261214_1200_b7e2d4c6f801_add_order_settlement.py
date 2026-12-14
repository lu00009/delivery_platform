"""add orders.settlement and orders.settlement_reason

Revision ID: b7e2d4c6f801
Revises: a4f1c2d3e5b6
Create Date: 2026-12-14 12:00:00+00:00

Expand-only: two nullable columns the previous release never reads or writes.
They record how an admin settled the money of an order cancelled or failed
with less than a full refund (retain_platform or compensate_merchant).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2d4c6f801"
down_revision: str | None = "a4f1c2d3e5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("settlement", sa.String(length=32), nullable=True))
    op.add_column("orders", sa.Column("settlement_reason", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "settlement_reason")
    op.drop_column("orders", "settlement")
