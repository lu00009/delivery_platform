"""payout transfers: our reference at the payout provider, and its own status

Revision ID: c8e0a2b4d6f9
Revises: b7d9f1a3c5e8
Create Date: 2026-12-31 10:00:00+00:00

Expand-only: nullable columns the previous release never reads or writes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e0a2b4d6f9"
down_revision: str | None = "b7d9f1a3c5e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("payouts", sa.Column("transfer_reference", sa.String(length=20), nullable=True))
    op.add_column("payouts", sa.Column("provider_status", sa.String(length=32), nullable=True))
    op.create_unique_constraint(
        op.f("uq_payouts_transfer_reference"), "payouts", ["transfer_reference"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_payouts_transfer_reference"), "payouts", type_="unique")
    op.drop_column("payouts", "provider_status")
    op.drop_column("payouts", "transfer_reference")
