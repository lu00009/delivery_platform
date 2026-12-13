"""add order status lifecycle, dispatch status, status history and order events outbox

Revision ID: b10719438977
Revises: 159587a062b0
Create Date: 2026-12-11 17:00:00.000000+00:00

Expand-only. The previous release keeps working against this schema:

- ``order_status`` gains the rest of the SRS 4.2 lifecycle; the old code
  writes only ``pending_payment`` and ``cancelled``, which stay.
- ``orders.dispatch_status`` is NOT NULL with a server default, so the old
  code's INSERTs (which do not name it) still work.
- ``order_status_history`` and ``order_events`` are new tables the old code
  never reads. Orders placed by the old release have no history row; the
  timeline then simply starts later.

Postgres cannot drop enum values, so the downgrade leaves the new
``order_status`` values in place (unused); the downgrade of 159587a062b0
drops the type.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b10719438977"
down_revision: str | None = "159587a062b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_ORDER_STATUSES = (
    "payment_confirmed",
    "accepted",
    "preparing",
    "ready_for_pickup",
    "courier_assigned",
    "picked_up",
    "on_the_way",
    "delivered",
    "rejected",
    "failed",
)

# Existing type: referenced, never created or dropped here.
order_status = postgresql.ENUM(name="order_status", create_type=False)
dispatch_status = postgresql.ENUM("not_started", "searching", "assigned", name="dispatch_status")
order_actor_role = postgresql.ENUM(
    "customer", "merchant", "courier", "admin", "system", name="order_actor_role"
)


def _timestamps() -> list[sa.Column[object]]:
    return [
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
    ]


def upgrade() -> None:
    # Allowed inside the migration's transaction (PostgreSQL 12+); the values
    # are usable once it commits.
    for value in NEW_ORDER_STATUSES:
        op.execute(f"ALTER TYPE order_status ADD VALUE IF NOT EXISTS '{value}'")

    dispatch_status.create(op.get_bind())
    order_actor_role.create(op.get_bind())

    op.add_column(
        "orders",
        sa.Column(
            "dispatch_status",
            postgresql.ENUM(name="dispatch_status", create_type=False),
            server_default="not_started",
            nullable=False,
        ),
    )

    op.create_table(
        "order_status_history",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", order_status, nullable=True),
        sa.Column("to_status", order_status, nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "actor_role",
            postgresql.ENUM(name="order_actor_role", create_type=False),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "(actor_role = 'system') = (actor_user_id IS NULL)",
            name=op.f("ck_order_status_history_actor_user_matches_role"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_order_status_history_actor_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_status_history_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_status_history")),
    )
    op.create_index(
        "ix_order_status_history_actor_user_id",
        "order_status_history",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_order_status_history_order_id_created_at",
        "order_status_history",
        ["order_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "order_events",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_events_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_events")),
    )
    op.create_index("ix_order_events_order_id", "order_events", ["order_id"], unique=False)
    op.create_index(
        "ix_order_events_unprocessed",
        "order_events",
        ["id"],
        unique=False,
        postgresql_where="processed_at IS NULL",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_order_events_unprocessed",
        table_name="order_events",
        postgresql_where="processed_at IS NULL",
    )
    op.drop_index("ix_order_events_order_id", table_name="order_events")
    op.drop_table("order_events")
    op.drop_index("ix_order_status_history_order_id_created_at", table_name="order_status_history")
    op.drop_index("ix_order_status_history_actor_user_id", table_name="order_status_history")
    op.drop_table("order_status_history")
    op.drop_column("orders", "dispatch_status")
    order_actor_role.drop(op.get_bind())
    dispatch_status.drop(op.get_bind())
