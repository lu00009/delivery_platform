"""AdamaGo Send: an admin's settlement when failing a parcel without a full refund

Revision ID: f1a3c5e7b9d2
Revises: e98c150b8edc
Create Date: 2026-12-22 10:00:00+00:00

Expand-only, safe with the previous release: ``parcel_orders`` gains the
nullable ``settlement`` and ``settlement_reason`` (no default, no rewrite).
The previous release never reads them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1a3c5e7b9d2"
down_revision: str | None = "e98c150b8edc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("parcel_orders", sa.Column("settlement", sa.String(length=32), nullable=True))
    op.add_column(
        "parcel_orders", sa.Column("settlement_reason", sa.String(length=500), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("parcel_orders", "settlement_reason")
    op.drop_column("parcel_orders", "settlement")
