"""allow several payment attempts per checkout group

Revision ID: c3d5e7f9a1b2
Revises: b7e2d4c6f801
Create Date: 2026-12-14 13:00:00+00:00

Replaces the unique constraint on ``payments.checkout_group_id`` with a plain
index and two partial unique indexes: at most one active attempt (initiated or
pending) and at most one successful one (succeeded or refunded) per group.

Backward compatible: the previous release reads a group's payment with a
single-row query, which still works while a group has one attempt, and it
never creates a second one. Dropping a constraint drops no data. The
downgrade recreates the constraint and fails if a group already has several
attempts (merge or delete them first).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3d5e7f9a1b2"
down_revision: str | None = "b7e2d4c6f801"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE = "status IN ('initiated', 'pending')"
SUCCEEDED = "status IN ('succeeded', 'refunded', 'partially_refunded')"


def upgrade() -> None:
    op.drop_constraint("uq_payments_checkout_group_id", "payments", type_="unique")
    op.create_index("ix_payments_checkout_group_id", "payments", ["checkout_group_id"])
    op.create_index(
        "uq_payments_one_active_per_group",
        "payments",
        ["checkout_group_id"],
        unique=True,
        postgresql_where=sa.text(ACTIVE),
    )
    op.create_index(
        "uq_payments_one_success_per_group",
        "payments",
        ["checkout_group_id"],
        unique=True,
        postgresql_where=sa.text(SUCCEEDED),
    )


def downgrade() -> None:
    op.drop_index("uq_payments_one_success_per_group", table_name="payments")
    op.drop_index("uq_payments_one_active_per_group", table_name="payments")
    op.drop_index("ix_payments_checkout_group_id", table_name="payments")
    op.create_unique_constraint("uq_payments_checkout_group_id", "payments", ["checkout_group_id"])
