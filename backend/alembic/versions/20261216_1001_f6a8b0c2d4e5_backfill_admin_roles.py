"""backfill admin roles: existing admins become super_admin

Revision ID: f6a8b0c2d4e5
Revises: e5f7a9b1c3d4
Create Date: 2026-12-16 10:01:00+00:00

Data only, separate from the schema change. Before roles existed every admin
could do everything, so each admin without a role gets ``super_admin`` and
nobody loses access. Admins are a handful of rows: one UPDATE. The previous
release never reads ``admin_role_id``. The downgrade leaves the data.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a8b0c2d4e5"
down_revision: str | None = "e5f7a9b1c3d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SUPER_ADMIN_ID = "01a2803b-b41f-7217-8bc1-5424a78ff200"


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE users SET admin_role_id = CAST(:role_id AS uuid) "
            "WHERE role = 'admin' AND admin_role_id IS NULL"
        ).bindparams(role_id=SUPER_ADMIN_ID)
    )


def downgrade() -> None:
    pass
