"""add delivery offers, dispatch jobs and delivery issues

Revision ID: 98dcd6366649
Revises: c4a7e2d91f05
Create Date: 2026-12-13 17:56:18.808197+00:00

Expand-only. The previous release keeps working against this schema:

- ``delivery_offers``, ``dispatch_jobs`` and ``delivery_issues`` are new
  tables the old code never touches.
- The new ``orders`` columns are nullable or have defaults
  (``delivery_otp_attempts`` 0, ``needs_attention`` false), so the old code's
  inserts still pass the new check constraints.
- ``upload_purpose`` gains ``delivery_issue_photo``; the old code never
  writes or reads it.

Postgres cannot drop enum values, so the downgrade leaves
``delivery_issue_photo`` in place (unused).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "98dcd6366649"
down_revision: str | None = "c4a7e2d91f05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

delivery_offer_status = postgresql.ENUM(
    "offered", "accepted", "declined", "expired", name="delivery_offer_status"
)
delivery_issue_type = postgresql.ENUM(
    "CUSTOMER_UNREACHABLE",
    "WRONG_LOCATION",
    "MERCHANT_NOT_READY",
    "ORDER_UNAVAILABLE",
    "OTHER",
    name="delivery_issue_type",
)


def _ref(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(name=name, create_type=False)


def _id_and_timestamps() -> list[sa.Column[object]]:
    return [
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
    ]


def upgrade() -> None:
    op.execute("ALTER TYPE upload_purpose ADD VALUE IF NOT EXISTS 'delivery_issue_photo'")

    delivery_offer_status.create(op.get_bind())
    delivery_issue_type.create(op.get_bind())

    op.create_table(
        "delivery_offers",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            _ref("delivery_offer_status"),
            server_default="offered",
            nullable=False,
        ),
        sa.Column("round", sa.SmallInteger(), nullable=False),
        sa.Column("radius_m", sa.Integer(), nullable=False),
        sa.Column("distance_m", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decline_reason", sa.String(length=200), nullable=True),
        *_id_and_timestamps(),
        sa.CheckConstraint(
            "(status IN ('accepted', 'declined')) = (responded_at IS NOT NULL)",
            name=op.f("ck_delivery_offers_responded_at_when_answered"),
        ),
        sa.CheckConstraint(
            "decline_reason IS NULL OR status = 'declined'",
            name=op.f("ck_delivery_offers_decline_reason_when_declined"),
        ),
        sa.CheckConstraint(
            "distance_m >= 0", name=op.f("ck_delivery_offers_distance_m_non_negative")
        ),
        sa.CheckConstraint("radius_m > 0", name=op.f("ck_delivery_offers_radius_m_positive")),
        sa.CheckConstraint("round >= 1", name=op.f("ck_delivery_offers_round_positive")),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            name=op.f("fk_delivery_offers_courier_id_couriers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_delivery_offers_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delivery_offers")),
    )
    op.create_index("ix_delivery_offers_order_id", "delivery_offers", ["order_id"])
    # A courier has at most one open offer.
    op.create_index(
        "uq_delivery_offers_courier_id_offered",
        "delivery_offers",
        ["courier_id"],
        unique=True,
        postgresql_where=sa.text("status = 'offered'"),
    )

    op.create_table(
        "dispatch_jobs",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rounds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_round_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_offer_id", sa.Uuid(), nullable=True),
        *_id_and_timestamps(),
        sa.CheckConstraint("rounds >= 0", name=op.f("ck_dispatch_jobs_rounds_non_negative")),
        sa.ForeignKeyConstraint(
            ["current_offer_id"],
            ["delivery_offers.id"],
            name=op.f("fk_dispatch_jobs_current_offer_id_delivery_offers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_dispatch_jobs_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispatch_jobs")),
        sa.UniqueConstraint("order_id", name=op.f("uq_dispatch_jobs_order_id")),
    )

    op.create_table(
        "delivery_issues",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("courier_id", sa.Uuid(), nullable=False),
        sa.Column("type", _ref("delivery_issue_type"), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("photo_key", sa.String(length=200), nullable=True),
        *_id_and_timestamps(),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            name=op.f("fk_delivery_issues_courier_id_couriers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_delivery_issues_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delivery_issues")),
    )
    op.create_index(op.f("ix_delivery_issues_courier_id"), "delivery_issues", ["courier_id"])
    op.create_index("ix_delivery_issues_order_id", "delivery_issues", ["order_id"])

    op.add_column(
        "orders",
        sa.Column("delivery_otp_attempts", sa.SmallInteger(), server_default="0", nullable=False),
    )
    op.add_column(
        "orders",
        sa.Column("courier_arrived_merchant_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("courier_arrived_customer_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("needs_attention", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "orders", sa.Column("needs_attention_reason", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "orders", sa.Column("needs_attention_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_orders_delivery_otp_attempts_non_negative"), "orders", "delivery_otp_attempts >= 0"
    )
    op.create_check_constraint(
        op.f("ck_orders_needs_attention_at_when_flagged"),
        "orders",
        "needs_attention = (needs_attention_at IS NOT NULL)",
    )
    op.create_index(
        "ix_orders_dispatch_searching",
        "orders",
        ["id"],
        postgresql_where=sa.text("dispatch_status = 'searching'"),
    )
    op.create_index(
        "ix_orders_needs_attention_at",
        "orders",
        ["needs_attention_at"],
        postgresql_where=sa.text("needs_attention"),
    )


def downgrade() -> None:
    op.drop_index("ix_orders_needs_attention_at", table_name="orders")
    op.drop_index("ix_orders_dispatch_searching", table_name="orders")
    op.drop_constraint(op.f("ck_orders_needs_attention_at_when_flagged"), "orders", type_="check")
    op.drop_constraint(
        op.f("ck_orders_delivery_otp_attempts_non_negative"), "orders", type_="check"
    )
    op.drop_column("orders", "needs_attention_at")
    op.drop_column("orders", "needs_attention_reason")
    op.drop_column("orders", "needs_attention")
    op.drop_column("orders", "courier_arrived_customer_at")
    op.drop_column("orders", "courier_arrived_merchant_at")
    op.drop_column("orders", "delivery_otp_attempts")

    op.drop_index("ix_delivery_issues_order_id", table_name="delivery_issues")
    op.drop_index(op.f("ix_delivery_issues_courier_id"), table_name="delivery_issues")
    op.drop_table("delivery_issues")
    op.drop_table("dispatch_jobs")
    op.drop_index("uq_delivery_offers_courier_id_offered", table_name="delivery_offers")
    op.drop_index("ix_delivery_offers_order_id", table_name="delivery_offers")
    op.drop_table("delivery_offers")

    delivery_issue_type.drop(op.get_bind())
    delivery_offer_status.drop(op.get_bind())
