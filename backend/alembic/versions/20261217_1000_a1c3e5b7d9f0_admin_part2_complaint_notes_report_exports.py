"""admin part 2: complaint notes and order links, report exports

Revision ID: a1c3e5b7d9f0
Revises: f6a8b0c2d4e5
Create Date: 2026-12-17 10:00:00+00:00

Expand-only, safe with the previous release:

- ``complaint_event_type`` gains ``note_added`` and ``order_linked``. The
  previous release never writes them, and reads events only to list them.
  The downgrade leaves the values: Postgres cannot drop an enum value, and
  no older code depends on their absence.
- ``complaint_events.order_id``: nullable, so existing rows and the previous
  release's inserts stay valid.
- New ``report_exports`` table, unread by the previous release.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a1c3e5b7d9f0"
down_revision: str | None = "f6a8b0c2d4e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE complaint_event_type ADD VALUE IF NOT EXISTS 'note_added'")
    op.execute("ALTER TYPE complaint_event_type ADD VALUE IF NOT EXISTS 'order_linked'")

    op.add_column("complaint_events", sa.Column("order_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_complaint_events_order_id_orders"),
        "complaint_events",
        "orders",
        ["order_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "report_exports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("report", sa.String(length=32), nullable=False),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("object_key", sa.String(length=255), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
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
            "report IN ('sales', 'merchants', 'couriers', 'cancellations', 'commission', "
            "'settlement')",
            name=op.f("ck_report_exports_report_known"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'ready', 'failed')",
            name=op.f("ck_report_exports_status_known"),
        ),
        sa.CheckConstraint(
            "(status = 'ready') = (object_key IS NOT NULL AND finished_at IS NOT NULL)",
            name=op.f("ck_report_exports_object_key_when_ready"),
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_report_exports_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_exports")),
    )
    op.create_index(
        "ix_report_exports_requested_by_created_at",
        "report_exports",
        ["requested_by", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_report_exports_requested_by_created_at", table_name="report_exports")
    op.drop_table("report_exports")
    op.drop_constraint(
        op.f("fk_complaint_events_order_id_orders"), "complaint_events", type_="foreignkey"
    )
    op.drop_column("complaint_events", "order_id")
