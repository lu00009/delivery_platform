"""add payments, payment webhook events and refunds

Revision ID: c4a7e2d91f05
Revises: b10719438977
Create Date: 2026-12-13 10:00:00.000000+00:00

Expand-only. The previous release keeps working against this schema:

- ``checkout_group_status`` gains ``paid``; the old code never writes or
  reads it.
- ``payments``, ``payment_webhook_events`` and ``refunds`` are new tables the
  old code never touches.

Postgres cannot drop enum values, so the downgrade leaves ``paid`` in place
(unused); the downgrade of 159587a062b0 drops the type.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4a7e2d91f05"
down_revision: str | None = "b10719438977"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

payment_provider = postgresql.ENUM("chapa", "telebirr", "fake", name="payment_provider")
payment_status = postgresql.ENUM(
    "initiated",
    "pending",
    "succeeded",
    "failed",
    "cancelled",
    "refunded",
    "partially_refunded",
    name="payment_status",
)
refund_status = postgresql.ENUM(
    "requested", "processed", "failed", "manual_required", name="refund_status"
)


def _ref(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(name=name, create_type=False)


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
    op.execute("ALTER TYPE checkout_group_status ADD VALUE IF NOT EXISTS 'paid'")

    payment_provider.create(op.get_bind())
    payment_status.create(op.get_bind())
    refund_status.create(op.get_bind())

    op.create_table(
        "payments",
        sa.Column("checkout_group_id", sa.Uuid(), nullable=False),
        sa.Column("provider", _ref("payment_provider"), nullable=False),
        sa.Column("tx_ref", sa.String(length=64), nullable=False),
        sa.Column("provider_reference", sa.String(length=128), nullable=True),
        sa.Column("amount_santim", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="ETB", nullable=False),
        sa.Column("status", _ref("payment_status"), nullable=False),
        sa.Column("checkout_url", sa.String(length=2048), nullable=True),
        sa.Column("raw_init_response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("raw_verify_response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("failure_reason", sa.String(length=500), nullable=True),
        sa.Column("amount_mismatch", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("amount_santim > 0", name=op.f("ck_payments_amount_santim_positive")),
        sa.CheckConstraint("currency = 'ETB'", name=op.f("ck_payments_currency_etb")),
        sa.CheckConstraint(
            "status NOT IN ('succeeded', 'refunded', 'partially_refunded') OR paid_at IS NOT NULL",
            name=op.f("ck_payments_paid_at_set_when_paid"),
        ),
        sa.ForeignKeyConstraint(
            ["checkout_group_id"],
            ["checkout_groups.id"],
            name=op.f("fk_payments_checkout_group_id_checkout_groups"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("checkout_group_id", name=op.f("uq_payments_checkout_group_id")),
        sa.UniqueConstraint("tx_ref", name=op.f("uq_payments_tx_ref")),
    )
    op.create_index(
        "ix_payments_status_created_at", "payments", ["status", "created_at"], unique=False
    )

    op.create_table(
        "payment_webhook_events",
        sa.Column("provider", _ref("payment_provider"), nullable=False),
        sa.Column("tx_ref", sa.String(length=64), nullable=True),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("raw_body", sa.Text(), nullable=False),
        sa.Column(
            "headers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("signature_valid", sa.Boolean(), nullable=False),
        sa.Column("processed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_payment_webhook_events_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_webhook_events")),
    )
    op.create_index(
        "ix_payment_webhook_events_payment_id",
        "payment_webhook_events",
        ["payment_id"],
        unique=False,
    )
    op.create_index(
        "ix_payment_webhook_events_tx_ref", "payment_webhook_events", ["tx_ref"], unique=False
    )

    op.create_table(
        "refunds",
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("amount_santim", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", _ref("refund_status"), nullable=False),
        sa.Column("provider_reference", sa.String(length=128), nullable=True),
        sa.Column("raw_response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("failure_reason", sa.String(length=500), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("amount_santim > 0", name=op.f("ck_refunds_amount_santim_positive")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_refunds_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_refunds_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refunds")),
    )
    op.create_index("ix_refunds_payment_id", "refunds", ["payment_id"], unique=False)
    op.create_index(
        "ix_refunds_status_created_at", "refunds", ["status", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_refunds_status_created_at", table_name="refunds")
    op.drop_index("ix_refunds_payment_id", table_name="refunds")
    op.drop_table("refunds")
    op.drop_index("ix_payment_webhook_events_tx_ref", table_name="payment_webhook_events")
    op.drop_index("ix_payment_webhook_events_payment_id", table_name="payment_webhook_events")
    op.drop_table("payment_webhook_events")
    op.drop_index("ix_payments_status_created_at", table_name="payments")
    op.drop_table("payments")
    refund_status.drop(op.get_bind())
    payment_status.drop(op.get_bind())
    payment_provider.drop(op.get_bind())
