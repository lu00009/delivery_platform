"""Merge the AdamaGo Send chain with the courier, payout and merchant-type chain

Revision ID: a7c9e1b3d5f7
Revises: f1a3c5e7b9d2, f6b8d0e2a4c5
Create Date: 2026-12-22 11:00:00+00:00

No schema change: both chains branched from ``c3e5a7b9d1f2`` and touch
different tables, so this only joins them back into one head.
"""

from collections.abc import Sequence

revision: str = "a7c9e1b3d5f7"
down_revision: str | Sequence[str] | None = ("f1a3c5e7b9d2", "f6b8d0e2a4c5")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
