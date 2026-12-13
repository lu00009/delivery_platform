"""add ledger entries, payouts, reviews and complaints

Revision ID: dc70867c1f68
Revises: 5e3275055013
Create Date: 2026-12-13 20:49:46.335580+00:00

Expand-only. ``ledger_entries``, ``payouts``, ``reviews``, ``complaints`` and
``complaint_events`` are new tables the previous release never touches, so it
keeps working against this schema. (The previous release does not write
ledger entries; orders delivered or refunded while it runs have none.)

``ledger_entries`` is append-only and balanced, enforced in the database:

- ``ledger_entries_append_only`` (BEFORE UPDATE OR DELETE, per row) and
  ``ledger_entries_no_truncate`` (BEFORE TRUNCATE) raise;
- ``ledger_entries_balanced`` is a deferred constraint trigger: at commit
  (or ``SET CONSTRAINTS ... IMMEDIATE``) the entries of each inserted row's
  ``event_key`` must sum to zero.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "dc70867c1f68"
down_revision: str | None = "5e3275055013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUMS = [
    postgresql.ENUM("merchant", "courier", name="payout_party_type"),
    postgresql.ENUM("requested", "paid", "cancelled", name="payout_status"),
    postgresql.ENUM("bank_transfer", "telebirr", name="payout_method"),
    postgresql.ENUM(
        "order_payment",
        "commission",
        "courier_fee",
        "refund",
        "payout",
        "adjustment",
        name="ledger_entry_type",
    ),
    postgresql.ENUM("merchant", "courier", name="review_target"),
    postgresql.ENUM("customer", "merchant", "courier", "admin", name="complaint_party_role"),
    postgresql.ENUM(
        "late_delivery",
        "missing_or_wrong_items",
        "quality",
        "payment",
        "payout",
        "behaviour",
        "app_problem",
        "other",
        name="complaint_category",
    ),
    postgresql.ENUM("open", "in_progress", "resolved", "rejected", name="complaint_status"),
    postgresql.ENUM("created", "assigned", "status_changed", name="complaint_event_type"),
]

ACCOUNT_PATTERN = (
    r"^(platform|payment_gateway|(merchant|courier|customer):"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)

CREATE_LEDGER_TRIGGERS = [
    """
    CREATE FUNCTION ledger_entries_forbid_change() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        RAISE EXCEPTION 'ledger_entries is append-only: % is not allowed', TG_OP
            USING ERRCODE = 'restrict_violation';
    END;
    $$
    """,
    """
    CREATE TRIGGER ledger_entries_append_only
    BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION ledger_entries_forbid_change()
    """,
    """
    CREATE TRIGGER ledger_entries_no_truncate
    BEFORE TRUNCATE ON ledger_entries
    FOR EACH STATEMENT EXECUTE FUNCTION ledger_entries_forbid_change()
    """,
    """
    CREATE FUNCTION ledger_entries_check_balanced() RETURNS trigger
    LANGUAGE plpgsql AS $$
    DECLARE
        total bigint;
    BEGIN
        SELECT sum(amount_santim) INTO total FROM ledger_entries WHERE event_key = NEW.event_key;
        IF total <> 0 THEN
            RAISE EXCEPTION 'ledger event % does not balance: sum is %', NEW.event_key, total
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NULL;
    END;
    $$
    """,
    """
    CREATE CONSTRAINT TRIGGER ledger_entries_balanced
    AFTER INSERT ON ledger_entries
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION ledger_entries_check_balanced()
    """,
]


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
    bind = op.get_bind()
    for enum in ENUMS:
        enum.create(bind)

    op.create_table(
        "payouts",
        sa.Column("party_type", _ref("payout_party_type"), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("amount_santim", sa.BigInteger(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("status", _ref("payout_status"), nullable=False),
        sa.Column("method", _ref("payout_method"), nullable=True),
        sa.Column("reference", sa.String(length=128), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column("paid_by_admin_id", sa.Uuid(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        *_id_and_timestamps(),
        sa.CheckConstraint(
            "(status = 'cancelled') = (cancelled_at IS NOT NULL)",
            name=op.f("ck_payouts_cancelled_at_when_cancelled"),
        ),
        sa.CheckConstraint(
            "(status = 'paid') = (paid_at IS NOT NULL AND paid_by_admin_id IS NOT NULL "
            "AND reference IS NOT NULL AND method IS NOT NULL)",
            name=op.f("ck_payouts_paid_fields_when_paid"),
        ),
        sa.CheckConstraint("amount_santim > 0", name=op.f("ck_payouts_amount_santim_positive")),
        sa.CheckConstraint("period_start <= period_end", name=op.f("ck_payouts_period_ordered")),
        sa.ForeignKeyConstraint(
            ["created_by_admin_id"],
            ["users.id"],
            name=op.f("fk_payouts_created_by_admin_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["paid_by_admin_id"],
            ["users.id"],
            name=op.f("fk_payouts_paid_by_admin_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payouts")),
    )
    op.create_index(
        "ix_payouts_party_type_party_id_status", "payouts", ["party_type", "party_id", "status"]
    )
    op.create_index("ix_payouts_status_created_at", "payouts", ["status", "created_at"])

    op.create_table(
        "ledger_entries",
        sa.Column("event_key", sa.String(length=64), nullable=False),
        sa.Column("account", sa.String(length=64), nullable=False),
        sa.Column("entry_type", _ref("ledger_entry_type"), nullable=False),
        sa.Column("amount_santim", sa.BigInteger(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("refund_id", sa.Uuid(), nullable=True),
        sa.Column("payout_id", sa.Uuid(), nullable=True),
        *_id_and_timestamps(),
        sa.CheckConstraint(
            f"account ~ '{ACCOUNT_PATTERN}'", name=op.f("ck_ledger_entries_account_format")
        ),
        sa.CheckConstraint(
            "amount_santim <> 0", name=op.f("ck_ledger_entries_amount_santim_non_zero")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_ledger_entries_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_ledger_entries_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payout_id"],
            ["payouts.id"],
            name=op.f("fk_ledger_entries_payout_id_payouts"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["refund_id"],
            ["refunds.id"],
            name=op.f("fk_ledger_entries_refund_id_refunds"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_entries")),
        sa.UniqueConstraint(
            "event_key",
            "account",
            "entry_type",
            name="uq_ledger_entries_event_key_account_entry_type",
        ),
    )
    op.create_index(
        "ix_ledger_entries_account_created_at", "ledger_entries", ["account", "created_at"]
    )
    op.create_index("ix_ledger_entries_order_id", "ledger_entries", ["order_id"])
    op.create_index("ix_ledger_entries_payout_id", "ledger_entries", ["payout_id"])
    for statement in CREATE_LEDGER_TRIGGERS:
        op.execute(statement)

    op.create_table(
        "reviews",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("target", _ref("review_target"), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=True),
        sa.Column("courier_id", sa.Uuid(), nullable=True),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        *_id_and_timestamps(),
        sa.CheckConstraint(
            "(target = 'merchant' AND merchant_id IS NOT NULL AND courier_id IS NULL) "
            "OR (target = 'courier' AND courier_id IS NOT NULL AND merchant_id IS NULL)",
            name=op.f("ck_reviews_target_matches_party"),
        ),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_reviews_rating_range")),
        sa.ForeignKeyConstraint(
            ["courier_id"],
            ["couriers.id"],
            name=op.f("fk_reviews_courier_id_couriers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["users.id"],
            name=op.f("fk_reviews_customer_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_reviews_merchant_id_merchants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_reviews_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reviews")),
        sa.UniqueConstraint("order_id", "target", name="uq_reviews_order_id_target"),
    )
    op.create_index("ix_reviews_courier_id_created_at", "reviews", ["courier_id", "created_at"])
    op.create_index("ix_reviews_customer_id", "reviews", ["customer_id"])
    op.create_index("ix_reviews_merchant_id_created_at", "reviews", ["merchant_id", "created_at"])

    op.create_table(
        "complaints",
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_role", _ref("complaint_party_role"), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("category", _ref("complaint_category"), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("status", _ref("complaint_status"), nullable=False),
        sa.Column("assigned_admin_id", sa.Uuid(), nullable=True),
        sa.Column("resolution_note", sa.String(length=1000), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        *_id_and_timestamps(),
        sa.CheckConstraint(
            "(status IN ('resolved', 'rejected')) = "
            "(resolution_note IS NOT NULL AND closed_at IS NOT NULL)",
            name=op.f("ck_complaints_resolution_when_closed"),
        ),
        sa.CheckConstraint(
            "created_by_role <> 'admin'", name=op.f("ck_complaints_created_by_not_admin")
        ),
        sa.ForeignKeyConstraint(
            ["assigned_admin_id"],
            ["users.id"],
            name=op.f("fk_complaints_assigned_admin_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_complaints_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_complaints_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaints")),
    )
    op.create_index("ix_complaints_assigned_admin_id", "complaints", ["assigned_admin_id"])
    op.create_index(
        "ix_complaints_created_by_user_id_created_at",
        "complaints",
        ["created_by_user_id", "created_at"],
    )
    op.create_index("ix_complaints_order_id", "complaints", ["order_id"])
    op.create_index("ix_complaints_status_created_at", "complaints", ["status", "created_at"])

    op.create_table(
        "complaint_events",
        sa.Column("complaint_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", _ref("complaint_event_type"), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("actor_role", _ref("complaint_party_role"), nullable=False),
        sa.Column("from_status", _ref("complaint_status"), nullable=True),
        sa.Column("to_status", _ref("complaint_status"), nullable=True),
        sa.Column("assigned_admin_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.String(length=1000), nullable=True),
        *_id_and_timestamps(),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_complaint_events_actor_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_admin_id"],
            ["users.id"],
            name=op.f("fk_complaint_events_assigned_admin_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_complaint_events_complaint_id_complaints"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaint_events")),
    )
    op.create_index(
        "ix_complaint_events_complaint_id_created_at",
        "complaint_events",
        ["complaint_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("complaint_events")
    op.drop_table("complaints")
    op.drop_table("reviews")
    # Dropping the table drops its triggers; the functions go separately.
    op.drop_table("ledger_entries")
    op.execute("DROP FUNCTION IF EXISTS ledger_entries_check_balanced()")
    op.execute("DROP FUNCTION IF EXISTS ledger_entries_forbid_change()")
    op.drop_table("payouts")
    bind = op.get_bind()
    for enum in reversed(ENUMS):
        enum.drop(bind)
