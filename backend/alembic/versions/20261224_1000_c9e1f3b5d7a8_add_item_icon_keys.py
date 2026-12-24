"""item icon keys on categories, products and order items

Revision ID: c9e1f3b5d7a8
Revises: b8d0f2a4c6e8
Create Date: 2026-12-24 10:00:00+00:00

Expand-only, safe with the previous release: three nullable columns it never
reads or writes. Stored as text (the application checks the values), so a new
icon needs no migration. The next revision fills the categories.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9e1f3b5d7a8"
down_revision: str | None = "b8d0f2a4c6e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("platform_categories", "products", "order_items")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("icon_key", sa.String(length=32), nullable=True))


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_column(table, "icon_key")
