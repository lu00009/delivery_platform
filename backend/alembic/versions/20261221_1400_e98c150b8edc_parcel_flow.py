"""AdamaGo Send: the paid parcel flow (payment, dispatch, codes, ledger, events)

Revision ID: e98c150b8edc
Revises: e8b0d2f4a6c1
Create Date: 2026-12-21 14:00:00+00:00

Expand-only, safe with the previous release:

- ``parcel_status`` gains ``courier_at_pickup``, ``on_the_way``,
  ``at_dropoff`` and ``refused_at_pickup``; ``ledger_entry_type`` gains
  ``parcel_payment`` and ``cancellation_fee``; ``upload_purpose`` gains
  ``parcel_courier_photo``. The previous release never writes them; Postgres
  cannot drop an enum value, so the downgrade keeps them.
- ``parcel_orders`` gains nullable columns and NOT NULL counters with a
  constant server default (no table rewrite).
- ``delivery_offers.order_id``, ``dispatch_jobs.order_id`` and
  ``payments.checkout_group_id`` become nullable, next to new nullable
  ``parcel_id`` columns; a check keeps exactly one set. The previous release
  always sets the order / group column, so its rows pass the check.
- ``refunds.parcel_id`` and ``ledger_entries.parcel_id``: new nullable columns.
- New tables ``parcel_events``, ``parcel_waits`` and ``parcel_issues``,
  unread by the previous release.

The downgrade drops what was added; it refuses (NOT NULL) if parcel offers,
jobs or payments exist, which is the point: they would be lost.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e98c150b8edc"
down_revision: str | None = "e8b0d2f4a6c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_STATUSES = (
    ("courier_at_pickup", "courier_assigned"),
    ("on_the_way", "picked_up"),
    ("at_dropoff", "on_the_way"),
    ("refused_at_pickup", "returned"),
)
OBJECT_KEY = 200

parcel_refusal_reason = postgresql.ENUM(
    "PROHIBITED",
    "TOO_LARGE",
    "NOT_AS_DESCRIBED",
    "SENDER_ABSENT",
    name="parcel_refusal_reason",
    create_type=False,
)
parcel_wait_stop = postgresql.ENUM(
    "pickup", "dropoff", "return", name="parcel_wait_stop", create_type=False
)
parcel_issue_type = postgresql.ENUM(
    "SENDER_UNREACHABLE",
    "RECIPIENT_UNREACHABLE",
    "WRONG_LOCATION",
    "PARCEL_DAMAGED",
    "OTHER",
    name="parcel_issue_type",
    create_type=False,
)


NOW = sa.text("now()")


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    ]


def _parcel_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["parcel_id"],
        ["parcel_orders.id"],
        name=op.f(f"fk_{table}_parcel_id_parcel_orders"),
        ondelete="RESTRICT",
    )


def _courier_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["courier_id"],
        ["couriers.id"],
        name=op.f(f"fk_{table}_courier_id_couriers"),
        ondelete="RESTRICT",
    )


def _add_parcel_id(table: str) -> None:
    op.add_column(table, sa.Column("parcel_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f(f"fk_{table}_parcel_id_parcel_orders"),
        table,
        "parcel_orders",
        ["parcel_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    for value, after in NEW_STATUSES:
        op.execute(f"ALTER TYPE parcel_status ADD VALUE IF NOT EXISTS '{value}' AFTER '{after}'")
    op.execute("ALTER TYPE ledger_entry_type ADD VALUE IF NOT EXISTS 'parcel_payment'")
    op.execute("ALTER TYPE ledger_entry_type ADD VALUE IF NOT EXISTS 'cancellation_fee'")
    op.execute("ALTER TYPE upload_purpose ADD VALUE IF NOT EXISTS 'parcel_courier_photo'")
    for enum in (parcel_refusal_reason, parcel_wait_stop, parcel_issue_type):
        enum.create(op.get_bind())

    # parcel_orders
    t = "parcel_orders"
    for name in ("pickup_code_nonce", "delivery_code_nonce"):
        op.add_column(t, sa.Column(name, sa.String(length=64), nullable=True))
    for name in ("pickup_code_attempts", "delivery_code_attempts"):
        op.add_column(t, sa.Column(name, sa.Integer(), server_default="0", nullable=False))
    op.add_column(t, sa.Column("courier_id", sa.Uuid(), nullable=True))
    op.add_column(
        t, sa.Column("needs_attention", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column(t, sa.Column("needs_attention_reason", sa.String(length=64), nullable=True))
    op.add_column(t, sa.Column("needs_attention_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(t, sa.Column("pickup_photo_key", sa.String(length=OBJECT_KEY), nullable=True))
    op.add_column(t, sa.Column("refusal_reason", parcel_refusal_reason, nullable=True))
    op.add_column(t, sa.Column("refusal_photo_key", sa.String(length=OBJECT_KEY), nullable=True))
    op.add_column(t, sa.Column("cancellation_fee_santim", sa.BigInteger(), nullable=True))
    op.add_column(t, sa.Column("return_fee_santim", sa.BigInteger(), nullable=True))
    op.add_column(t, sa.Column("tracking_token", sa.String(length=64), nullable=True))
    op.create_unique_constraint(op.f("uq_parcel_orders_tracking_token"), t, ["tracking_token"])
    op.create_foreign_key(
        op.f("fk_parcel_orders_courier_id_couriers"),
        t,
        "couriers",
        ["courier_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_parcel_orders_courier_id", t, ["courier_id"], unique=False)
    op.create_index(
        "ix_parcel_orders_needs_attention_at",
        t,
        ["needs_attention_at"],
        unique=False,
        postgresql_where=sa.text("needs_attention"),
    )
    for name, condition in (
        ("pickup_code_attempts_non_negative", "pickup_code_attempts >= 0"),
        ("delivery_code_attempts_non_negative", "delivery_code_attempts >= 0"),
        (
            "cancellation_fee_santim_range",
            "cancellation_fee_santim IS NULL OR cancellation_fee_santim BETWEEN 0 AND total_santim",
        ),
        ("return_fee_santim_non_negative", "return_fee_santim IS NULL OR return_fee_santim >= 0"),
    ):
        op.create_check_constraint(op.f(f"ck_parcel_orders_{name}"), t, condition)

    # Offers, dispatch jobs and payments: an order/group or a parcel.
    for table, column in (
        ("delivery_offers", "order_id"),
        ("dispatch_jobs", "order_id"),
        ("payments", "checkout_group_id"),
    ):
        op.alter_column(table, column, existing_type=sa.Uuid(), nullable=True)
        _add_parcel_id(table)
        name = "one_target" if table == "payments" else "one_job"
        op.create_check_constraint(
            op.f(f"ck_{table}_{name}"), table, f"num_nonnulls({column}, parcel_id) = 1"
        )
    op.create_index("ix_delivery_offers_parcel_id", "delivery_offers", ["parcel_id"], unique=False)
    op.create_unique_constraint(op.f("uq_dispatch_jobs_parcel_id"), "dispatch_jobs", ["parcel_id"])
    op.create_index("ix_payments_parcel_id", "payments", ["parcel_id"], unique=False)
    op.create_index(
        "uq_payments_one_active_per_parcel",
        "payments",
        ["parcel_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('initiated', 'pending')"),
    )
    op.create_index(
        "uq_payments_one_success_per_parcel",
        "payments",
        ["parcel_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('succeeded', 'refunded', 'partially_refunded')"),
    )

    _add_parcel_id("refunds")
    op.create_index(op.f("ix_refunds_parcel_id"), "refunds", ["parcel_id"], unique=False)
    _add_parcel_id("ledger_entries")
    op.create_index("ix_ledger_entries_parcel_id", "ledger_entries", ["parcel_id"], unique=False)

    op.create_table(
        "parcel_events",
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        _parcel_fk("parcel_events"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parcel_events")),
    )
    op.create_index("ix_parcel_events_parcel_id", "parcel_events", ["parcel_id"], unique=False)
    op.create_index(
        "ix_parcel_events_unprocessed",
        "parcel_events",
        ["id"],
        unique=False,
        postgresql_where=sa.text("processed_at IS NULL"),
    )

    op.create_table(
        "parcel_waits",
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=False),
        sa.Column("stop", parcel_wait_stop, nullable=False),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extra_min", sa.Integer(), nullable=True),
        sa.Column("wait_fee_santim", sa.BigInteger(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "extra_min IS NULL OR extra_min >= 0",
            name=op.f("ck_parcel_waits_extra_min_non_negative"),
        ),
        sa.CheckConstraint(
            "wait_fee_santim IS NULL OR wait_fee_santim >= 0",
            name=op.f("ck_parcel_waits_wait_fee_santim_non_negative"),
        ),
        sa.CheckConstraint(
            "(ended_at IS NULL) = (extra_min IS NULL AND wait_fee_santim IS NULL)",
            name=op.f("ck_parcel_waits_ended_with_fee"),
        ),
        _parcel_fk("parcel_waits"),
        _courier_fk("parcel_waits"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parcel_waits")),
    )
    op.create_index("ix_parcel_waits_parcel_id", "parcel_waits", ["parcel_id"], unique=False)

    op.create_table(
        "parcel_issues",
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=False),
        sa.Column("type", parcel_issue_type, nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("photo_key", sa.String(length=OBJECT_KEY), nullable=True),
        *_timestamps(),
        _parcel_fk("parcel_issues"),
        _courier_fk("parcel_issues"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parcel_issues")),
    )
    op.create_index("ix_parcel_issues_parcel_id", "parcel_issues", ["parcel_id"], unique=False)
    op.create_index(
        op.f("ix_parcel_issues_courier_id"), "parcel_issues", ["courier_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_parcel_issues_courier_id"), table_name="parcel_issues")
    op.drop_index("ix_parcel_issues_parcel_id", table_name="parcel_issues")
    op.drop_table("parcel_issues")
    op.drop_index("ix_parcel_waits_parcel_id", table_name="parcel_waits")
    op.drop_table("parcel_waits")
    op.drop_index("ix_parcel_events_unprocessed", table_name="parcel_events")
    op.drop_index("ix_parcel_events_parcel_id", table_name="parcel_events")
    op.drop_table("parcel_events")

    op.drop_index("ix_ledger_entries_parcel_id", table_name="ledger_entries")
    op.drop_constraint(
        op.f("fk_ledger_entries_parcel_id_parcel_orders"), "ledger_entries", type_="foreignkey"
    )
    op.drop_column("ledger_entries", "parcel_id")
    op.drop_index(op.f("ix_refunds_parcel_id"), table_name="refunds")
    op.drop_constraint(op.f("fk_refunds_parcel_id_parcel_orders"), "refunds", type_="foreignkey")
    op.drop_column("refunds", "parcel_id")

    op.drop_index("uq_payments_one_success_per_parcel", table_name="payments")
    op.drop_index("uq_payments_one_active_per_parcel", table_name="payments")
    op.drop_index("ix_payments_parcel_id", table_name="payments")
    op.drop_constraint(op.f("uq_dispatch_jobs_parcel_id"), "dispatch_jobs", type_="unique")
    op.drop_index("ix_delivery_offers_parcel_id", table_name="delivery_offers")
    for table, column in (
        ("delivery_offers", "order_id"),
        ("dispatch_jobs", "order_id"),
        ("payments", "checkout_group_id"),
    ):
        name = "one_target" if table == "payments" else "one_job"
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
        op.drop_constraint(op.f(f"fk_{table}_parcel_id_parcel_orders"), table, type_="foreignkey")
        op.drop_column(table, "parcel_id")
        op.alter_column(table, column, existing_type=sa.Uuid(), nullable=False)

    t = "parcel_orders"
    for name in (
        "pickup_code_attempts_non_negative",
        "delivery_code_attempts_non_negative",
        "cancellation_fee_santim_range",
        "return_fee_santim_non_negative",
    ):
        op.drop_constraint(op.f(f"ck_parcel_orders_{name}"), t, type_="check")
    op.drop_index("ix_parcel_orders_needs_attention_at", table_name=t)
    op.drop_index("ix_parcel_orders_courier_id", table_name=t)
    op.drop_constraint(op.f("fk_parcel_orders_courier_id_couriers"), t, type_="foreignkey")
    op.drop_constraint(op.f("uq_parcel_orders_tracking_token"), t, type_="unique")
    for name in (
        "tracking_token",
        "return_fee_santim",
        "cancellation_fee_santim",
        "refusal_photo_key",
        "refusal_reason",
        "pickup_photo_key",
        "needs_attention_at",
        "needs_attention_reason",
        "needs_attention",
        "courier_id",
        "delivery_code_attempts",
        "pickup_code_attempts",
        "delivery_code_nonce",
        "pickup_code_nonce",
    ):
        op.drop_column(t, name)
    for enum in (parcel_issue_type, parcel_wait_stop, parcel_refusal_reason):
        enum.drop(op.get_bind())
