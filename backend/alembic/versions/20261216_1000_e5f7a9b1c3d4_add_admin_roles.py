"""add admin roles

Revision ID: e5f7a9b1c3d4
Revises: d4e6f8a0b2c3
Create Date: 2026-12-16 10:00:00+00:00

Expand-only: a new ``admin_roles`` table seeded with the four system roles,
and a nullable ``users.admin_role_id``. The previous release reads neither.
Existing admins get a role in the next revision (``f6a8b0c2d4e5``), a
separate data step.
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5f7a9b1c3d4"
down_revision: str | None = "d4e6f8a0b2c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy of app.modules.admins.permissions.SYSTEM_ROLES at this revision,
# with fixed UUIDv7s so every database has the same ids.
_ALL = [
    "overview.view",
    "merchants.view",
    "merchants.approve",
    "couriers.view",
    "couriers.approve",
    "customers.view",
    "customers.manage",
    "orders.view",
    "orders.manage",
    "complaints.manage",
    "finance.view",
    "finance.payout",
    "settings.edit",
    "audit.view",
    "admins.manage",
]
SUPER_ADMIN_ID = uuid.UUID("01a2803b-b41f-7217-8bc1-5424a78ff200")
SYSTEM_ROLES = [
    {
        "id": SUPER_ADMIN_ID,
        "name": "super_admin",
        "description": "Everything, including admin accounts.",
        "permissions": _ALL,
    },
    {
        "id": uuid.UUID("01a2803b-b41f-7218-87cc-3a6657048266"),
        "name": "operations",
        "description": "Merchant and courier onboarding, customers, orders and complaints.",
        "permissions": [
            "overview.view",
            "merchants.view",
            "merchants.approve",
            "couriers.view",
            "couriers.approve",
            "customers.view",
            "customers.manage",
            "orders.view",
            "orders.manage",
            "complaints.manage",
        ],
    },
    {
        "id": uuid.UUID("01a2803b-b41f-7219-b614-f1ed47e39b3a"),
        "name": "finance",
        "description": "Refunds, payouts and the ledger; read-only elsewhere.",
        "permissions": [
            "overview.view",
            "merchants.view",
            "couriers.view",
            "customers.view",
            "orders.view",
            "finance.view",
            "finance.payout",
        ],
    },
    {
        "id": uuid.UUID("01a2803b-b41f-721a-ad23-46041096d9c0"),
        "name": "support",
        "description": "Customers, orders and complaints.",
        "permissions": [
            "overview.view",
            "merchants.view",
            "couriers.view",
            "customers.view",
            "customers.manage",
            "orders.view",
            "complaints.manage",
        ],
    },
]


def upgrade() -> None:
    admin_roles = op.create_table(
        "admin_roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=200), server_default="", nullable=False),
        sa.Column(
            "permissions",
            postgresql.ARRAY(sa.String(length=50)),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("is_system", sa.Boolean(), server_default="false", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_roles")),
        sa.UniqueConstraint("name", name=op.f("uq_admin_roles_name")),
    )
    op.bulk_insert(admin_roles, [{**role, "is_system": True} for role in SYSTEM_ROLES])

    op.add_column("users", sa.Column("admin_role_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_users_admin_role_id"), "users", ["admin_role_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_users_admin_role_id_admin_roles"),
        "users",
        "admin_roles",
        ["admin_role_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_users_admin_role_admin_only"),
        "users",
        "admin_role_id IS NULL OR role = 'admin'",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_admin_role_admin_only"), "users", type_="check")
    op.drop_constraint(op.f("fk_users_admin_role_id_admin_roles"), "users", type_="foreignkey")
    op.drop_index(op.f("ix_users_admin_role_id"), table_name="users")
    op.drop_column("users", "admin_role_id")
    op.drop_table("admin_roles")
