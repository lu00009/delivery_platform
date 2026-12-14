"""add orders.stock_restored_at

Revision ID: a4f1c2d3e5b6
Revises: dc70867c1f68
Create Date: 2026-12-14 11:00:00+00:00

Expand-only: a nullable column the previous release never reads or writes, so
it keeps working against this schema. Stock restores done by the previous
release leave it NULL; that only matters for orders already final, which are
never restored again by the cancel/reject/fail paths (they cannot move again).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4f1c2d3e5b6"
down_revision: str | None = "dc70867c1f68"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "orders", sa.Column("stock_restored_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("orders", "stock_restored_at")
