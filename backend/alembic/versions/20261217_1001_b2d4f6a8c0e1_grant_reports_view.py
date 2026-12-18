"""grant reports.view to the super_admin, operations and finance system roles

Revision ID: b2d4f6a8c0e1
Revises: a1c3e5b7d9f0
Create Date: 2026-12-17 10:01:00+00:00

Data only. Keeps the seeded system roles in step with
``app.modules.admins.permissions.SYSTEM_ROLES``. The previous release ignores
permissions it does not know (``parse_permissions``), so it runs unchanged on
the upgraded data. Custom roles are left alone: an admin grants it to them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b2d4f6a8c0e1"
down_revision: str | None = "a1c3e5b7d9f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSION = "reports.view"
ROLES = ("super_admin", "operations", "finance")


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE admin_roles SET permissions = array_append(permissions, :permission), "
            "updated_at = now() "
            "WHERE is_system AND name = ANY(:roles) AND NOT (:permission = ANY(permissions))"
        ),
        {"permission": PERMISSION, "roles": list(ROLES)},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE admin_roles SET permissions = array_remove(permissions, :permission), "
            "updated_at = now() WHERE is_system AND name = ANY(:roles)"
        ),
        {"permission": PERMISSION, "roles": list(ROLES)},
    )
