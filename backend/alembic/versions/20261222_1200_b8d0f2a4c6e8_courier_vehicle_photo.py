"""courier vehicle photo document

Revision ID: b8d0f2a4c6e8
Revises: a7c9e1b3d5f7
Create Date: 2026-12-22 12:00:00+00:00

Expand-only: ``courier_document_type`` gains ``vehicle_photo``. The previous
release never writes it. Requiring it to submit is a code rule, not a
constraint, so existing couriers and documents are untouched.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b8d0f2a4c6e8"
down_revision: str | None = "a7c9e1b3d5f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE courier_document_type ADD VALUE IF NOT EXISTS 'vehicle_photo'")


def downgrade() -> None:
    # The enum value stays: Postgres cannot drop a value from an enum type.
    pass
