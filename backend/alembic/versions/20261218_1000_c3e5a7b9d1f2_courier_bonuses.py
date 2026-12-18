"""courier bonuses

Revision ID: c3e5a7b9d1f2
Revises: b2d4f6a8c0e1
Create Date: 2026-12-18 10:00:00+00:00

Expand-only, safe with the previous release: a new ``courier_bonuses``
table, unread by the previous release. A bonus's ledger entries use the
existing ``adjustment`` entry type, so no enum changes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3e5a7b9d1f2"
down_revision: str | None = "b2d4f6a8c0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "courier_bonuses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=False),
        sa.Column("amount_santim", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("granted_by_admin_id", sa.Uuid(), nullable=False),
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
            "amount_santim > 0", name=op.f("ck_courier_bonuses_amount_santim_positive")
        ),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            name=op.f("fk_courier_bonuses_courier_id_couriers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_admin_id"],
            ["users.id"],
            name=op.f("fk_courier_bonuses_granted_by_admin_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courier_bonuses")),
    )
    op.create_index(
        "ix_courier_bonuses_courier_id_created_at",
        "courier_bonuses",
        ["courier_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_courier_bonuses_courier_id_created_at", table_name="courier_bonuses")
    op.drop_table("courier_bonuses")
