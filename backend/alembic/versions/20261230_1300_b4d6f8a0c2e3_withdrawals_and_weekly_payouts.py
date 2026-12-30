"""withdrawals and weekly payouts

Revision ID: b4d6f8a0c2e3
Revises: a3c5e7f9b1d2
Create Date: 2026-12-30 13:00:00+00:00

Expand-only for the tables the previous release uses:

- ``payout_status`` gains ``processing`` and ``failed``, ``ledger_entry_type``
  gains ``payout_reserve`` and the ledger accepts the account
  ``payouts_pending``. The previous release never writes them.
- ``payouts``, ``payout_accounts``, ``couriers``, ``merchants`` and
  ``platform_settings`` gain columns that are nullable or have a default.
  ``payouts.created_by_admin_id`` becomes nullable.
- New tables: ``payout_batches``, ``payout_status_history``,
  ``payout_account_changes``, ``platform_funds_reports``.

Payouts requested by the previous release have no reservation in the ledger;
the code reserves them when they are next handled, so nothing is backfilled.

Rolling back: the previous release cannot read the new enum values, so once
this release has written payouts, roll back only after a downgrade. The
downgrade refuses to run while ledger reservations exist, because the ledger
is append-only.

New enum values cannot be used in the transaction that adds them, so the new
check constraint compares ``status::text``.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b4d6f8a0c2e3"
down_revision: str | None = "a3c5e7f9b1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_PATTERN = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
STATUSES_BEFORE = ("requested", "paid", "cancelled")
ENTRY_TYPES_BEFORE = (
    "order_payment",
    "commission",
    "courier_fee",
    "refund",
    "payout",
    "adjustment",
    "parcel_payment",
    "cancellation_fee",
)
PAID_CHECK = (
    "(status = 'paid') = "
    "(paid_at IS NOT NULL {admin}AND reference IS NOT NULL AND method IS NOT NULL)"
)
CANCELLED_CHECK = "(status = 'cancelled') = (cancelled_at IS NOT NULL)"


def _enum(name: str) -> postgresql.ENUM:
    """An enum type that already exists."""
    return postgresql.ENUM(name=name, create_type=False)


def _id_and_timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def _user_fk(table: str, column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], ["users.id"], name=op.f(f"fk_{table}_{column}_users"), ondelete="RESTRICT"
    )


def _account_check(accounts: str) -> None:
    op.drop_constraint(op.f("ck_ledger_entries_account_format"), "ledger_entries", type_="check")
    op.create_check_constraint(
        op.f("ck_ledger_entries_account_format"),
        "ledger_entries",
        f"account ~ '^({accounts}|(merchant|courier|customer):{UUID_PATTERN})$'",
    )


def upgrade() -> None:
    op.execute("ALTER TYPE payout_status ADD VALUE IF NOT EXISTS 'processing'")
    op.execute("ALTER TYPE payout_status ADD VALUE IF NOT EXISTS 'failed'")
    op.execute("ALTER TYPE ledger_entry_type ADD VALUE IF NOT EXISTS 'payout_reserve'")
    _account_check("platform|payment_gateway|payouts_pending")

    op.create_table(
        "payout_batches",
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *_id_and_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payout_batches")),
        sa.UniqueConstraint("run_date", name=op.f("uq_payout_batches_run_date")),
    )

    kind = sa.Enum("admin", "on_demand", "weekly", name="payout_kind")
    kind.create(op.get_bind())
    op.add_column(
        "payouts", sa.Column("kind", _enum("payout_kind"), server_default="admin", nullable=False)
    )
    op.add_column("payouts", sa.Column("batch_id", sa.Uuid(), nullable=True))
    op.add_column(
        "payouts", sa.Column("fee_santim", sa.BigInteger(), server_default="0", nullable=False)
    )
    op.add_column(
        "payouts",
        sa.Column("provider", sa.String(length=20), server_default="manual", nullable=False),
    )
    op.add_column("payouts", sa.Column("processing_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payouts", sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payouts", sa.Column("failure_reason", sa.String(length=500), nullable=True))
    op.add_column("payouts", sa.Column("to_method", _enum("payout_method"), nullable=True))
    op.add_column("payouts", sa.Column("to_holder_name", sa.String(length=200), nullable=True))
    op.add_column("payouts", sa.Column("to_bank_name", sa.String(length=100), nullable=True))
    op.add_column("payouts", sa.Column("to_account", sa.String(length=30), nullable=True))
    op.alter_column("payouts", "created_by_admin_id", existing_type=sa.Uuid(), nullable=True)
    op.create_foreign_key(
        op.f("fk_payouts_batch_id_payout_batches"),
        "payouts",
        "payout_batches",
        ["batch_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        op.f("uq_payouts_batch_id"), "payouts", ["batch_id", "party_type", "party_id"]
    )
    op.drop_constraint(op.f("ck_payouts_paid_fields_when_paid"), "payouts", type_="check")
    op.create_check_constraint(
        op.f("ck_payouts_paid_fields_when_paid"), "payouts", PAID_CHECK.format(admin="")
    )
    for name, condition in (
        ("fee_santim_below_amount", "fee_santim >= 0 AND fee_santim < amount_santim"),
        (
            "failed_fields_when_failed",
            "(status::text = 'failed') = (failed_at IS NOT NULL AND failure_reason IS NOT NULL)",
        ),
        ("admin_when_admin_kind", "(kind = 'admin') = (created_by_admin_id IS NOT NULL)"),
        ("batch_when_weekly", "(kind = 'weekly') = (batch_id IS NOT NULL)"),
    ):
        op.create_check_constraint(op.f(f"ck_payouts_{name}"), "payouts", condition)

    op.create_table(
        "payout_status_history",
        sa.Column("payout_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", _enum("payout_status"), nullable=True),
        sa.Column("to_status", _enum("payout_status"), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        *_id_and_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payout_status_history")),
        sa.ForeignKeyConstraint(
            ["payout_id"],
            ["payouts.id"],
            name=op.f("fk_payout_status_history_payout_id_payouts"),
            ondelete="RESTRICT",
        ),
        _user_fk("payout_status_history", "actor_user_id"),
    )
    op.create_index(
        "ix_payout_status_history_payout_id", "payout_status_history", ["payout_id", "created_at"]
    )

    op.add_column(
        "payout_accounts",
        sa.Column("withdrawals_blocked_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "payout_accounts", sa.Column("name_approved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "payout_accounts", sa.Column("name_approved_by_admin_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "payout_accounts", sa.Column("name_approval_reason", sa.String(length=500), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_payout_accounts_name_approved_by_admin_id_users"),
        "payout_accounts",
        "users",
        ["name_approved_by_admin_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "payout_account_changes",
        sa.Column("party_type", _enum("payout_party_type"), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column(
            "event",
            sa.Enum("added", "changed", "name_approved", name="payout_account_event"),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("before", sa.String(length=350), nullable=True),
        sa.Column("after", sa.String(length=350), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        *_id_and_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payout_account_changes")),
        _user_fk("payout_account_changes", "actor_user_id"),
    )
    op.create_index(
        "ix_payout_account_changes_created_at", "payout_account_changes", ["created_at"]
    )
    op.create_index(
        "ix_payout_account_changes_party",
        "payout_account_changes",
        ["party_type", "party_id", "created_at"],
    )

    op.create_table(
        "platform_funds_reports",
        sa.Column("balance_santim", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("reported_by_admin_id", sa.Uuid(), nullable=False),
        *_id_and_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_funds_reports")),
        _user_fk("platform_funds_reports", "reported_by_admin_id"),
        sa.CheckConstraint(
            "balance_santim >= 0",
            name=op.f("ck_platform_funds_reports_balance_santim_non_negative"),
        ),
    )
    op.create_index(
        "ix_platform_funds_reports_created_at", "platform_funds_reports", ["created_at"]
    )

    for table in ("couriers", "merchants"):
        op.add_column(
            table,
            sa.Column("auto_weekly_payout", sa.Boolean(), server_default="true", nullable=False),
        )

    op.add_column(
        "platform_settings",
        sa.Column("min_withdrawal_santim", sa.BigInteger(), server_default="10000", nullable=False),
    )
    op.add_column(
        "platform_settings",
        sa.Column("max_withdrawals_per_day", sa.Integer(), server_default="3", nullable=False),
    )
    op.add_column(
        "platform_settings",
        sa.Column("withdrawal_fee_santim", sa.BigInteger(), server_default="0", nullable=False),
    )
    for name, condition in (
        ("min_withdrawal_santim_range", "min_withdrawal_santim BETWEEN 1 AND 1000000"),
        ("max_withdrawals_per_day_range", "max_withdrawals_per_day BETWEEN 1 AND 50"),
        (
            "withdrawal_fee_santim_range",
            "withdrawal_fee_santim >= 0 AND withdrawal_fee_santim < min_withdrawal_santim",
        ),
    ):
        op.create_check_constraint(
            op.f(f"ck_platform_settings_{name}"), "platform_settings", condition
        )


def _recreate_enum(name: str, values: tuple[str, ...], columns: dict[str, str]) -> None:
    op.execute(f"ALTER TYPE {name} RENAME TO {name}_old")
    sa.Enum(*values, name=name).create(op.get_bind())
    for table, column in columns.items():
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {name} USING {column}::text::{name}"
        )
    op.execute(f"DROP TYPE {name}_old")


def downgrade() -> None:
    reserved = op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM ledger_entries WHERE entry_type::text = 'payout_reserve')"
        )
    )
    if reserved:
        raise RuntimeError("payouts were made with this release: the ledger cannot be downgraded")

    for name in (
        "withdrawal_fee_santim_range",
        "max_withdrawals_per_day_range",
        "min_withdrawal_santim_range",
    ):
        op.drop_constraint(op.f(f"ck_platform_settings_{name}"), "platform_settings", type_="check")
    for column in ("withdrawal_fee_santim", "max_withdrawals_per_day", "min_withdrawal_santim"):
        op.drop_column("platform_settings", column)
    for table in ("merchants", "couriers"):
        op.drop_column(table, "auto_weekly_payout")
    op.drop_table("platform_funds_reports")
    op.drop_table("payout_account_changes")
    sa.Enum(name="payout_account_event").drop(op.get_bind())
    for column in (
        "name_approval_reason",
        "name_approved_by_admin_id",
        "name_approved_at",
        "withdrawals_blocked_until",
    ):
        op.drop_column("payout_accounts", column)
    op.drop_table("payout_status_history")

    for name in (
        "batch_when_weekly",
        "admin_when_admin_kind",
        "failed_fields_when_failed",
        "fee_santim_below_amount",
        "paid_fields_when_paid",
        "cancelled_at_when_cancelled",
    ):
        op.drop_constraint(op.f(f"ck_payouts_{name}"), "payouts", type_="check")
    op.drop_constraint(op.f("uq_payouts_batch_id"), "payouts", type_="unique")
    for column in (
        "to_account",
        "to_bank_name",
        "to_holder_name",
        "to_method",
        "failure_reason",
        "failed_at",
        "processing_at",
        "provider",
        "fee_santim",
        "batch_id",
        "kind",
    ):
        op.drop_column("payouts", column)
    sa.Enum(name="payout_kind").drop(op.get_bind())
    op.drop_table("payout_batches")
    op.alter_column("payouts", "created_by_admin_id", existing_type=sa.Uuid(), nullable=False)
    _recreate_enum("payout_status", STATUSES_BEFORE, {"payouts": "status"})
    op.create_check_constraint(
        op.f("ck_payouts_paid_fields_when_paid"),
        "payouts",
        PAID_CHECK.format(admin="AND paid_by_admin_id IS NOT NULL "),
    )
    op.create_check_constraint(
        op.f("ck_payouts_cancelled_at_when_cancelled"), "payouts", CANCELLED_CHECK
    )

    _account_check("platform|payment_gateway")
    _recreate_enum("ledger_entry_type", ENTRY_TYPES_BEFORE, {"ledger_entries": "entry_type"})
