"""payout accounts

Revision ID: e5a7c9d1f3b4
Revises: d4f6b8c0e2a3
Create Date: 2026-12-21 11:00:00+00:00

Expand-only, safe with the previous release: a new ``payout_accounts``
table, unread by the previous release. It reuses the existing
``payout_party_type`` and ``payout_method`` enum types.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5a7c9d1f3b4"
down_revision: str | None = "d4f6b8c0e2a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ref(name: str) -> postgresql.ENUM:
    """An enum type that already exists."""
    return postgresql.ENUM(name=name, create_type=False)


def upgrade() -> None:
    op.create_table(
        "payout_accounts",
        sa.Column("party_type", _ref("payout_party_type"), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("method", _ref("payout_method"), nullable=False),
        sa.Column("account_holder_name", sa.String(length=200), nullable=False),
        sa.Column("bank_name", sa.String(length=100), nullable=True),
        sa.Column("account_number", sa.String(length=30), nullable=True),
        sa.Column("telebirr_phone", sa.String(length=16), nullable=True),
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
        sa.CheckConstraint(
            "(method = 'bank_transfer' AND bank_name IS NOT NULL "
            "AND account_number IS NOT NULL AND telebirr_phone IS NULL) "
            "OR (method = 'telebirr' AND telebirr_phone IS NOT NULL "
            "AND bank_name IS NULL AND account_number IS NULL)",
            name=op.f("ck_payout_accounts_fields_match_method"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payout_accounts")),
        sa.UniqueConstraint("party_type", "party_id", name=op.f("uq_payout_accounts_party_type")),
    )


def downgrade() -> None:
    op.drop_table("payout_accounts")
