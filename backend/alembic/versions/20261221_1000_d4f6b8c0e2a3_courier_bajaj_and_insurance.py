"""courier bajaj and vehicle insurance

Revision ID: d4f6b8c0e2a3
Revises: c3e5a7b9d1f2
Create Date: 2026-12-21 10:00:00+00:00

Expand-only, safe with the previous release:

- ``vehicle_type`` gains ``bajaj`` and ``courier_document_type`` gains
  ``insurance``. The previous release never writes either value.
- ``couriers`` gains two nullable columns, ``insurance_policy_number`` and
  ``insurance_expires_on``, unread by the previous release.
- ``plate_number_motor_only`` is recreated to allow a plate on a bajaj, and
  ``insurance_motor_only`` keeps insurance off bicycles and couriers on foot.
  Existing rows satisfy both, since no courier is a bajaj or has insurance yet.

The migrations run in one transaction (alembic/env.py), and Postgres refuses
a new enum value in the transaction that added it. So the check constraints
compare ``vehicle_type::text`` and never cast the literal 'bajaj' to the enum.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f6b8c0e2a3"
down_revision: str | None = "c3e5a7b9d1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MOTOR = "('motorbike', 'car', 'bajaj')"
MOTOR_BEFORE = "('motorbike', 'car')"


def upgrade() -> None:
    op.execute("ALTER TYPE vehicle_type ADD VALUE IF NOT EXISTS 'bajaj'")
    op.execute("ALTER TYPE courier_document_type ADD VALUE IF NOT EXISTS 'insurance'")

    op.add_column(
        "couriers", sa.Column("insurance_policy_number", sa.String(length=50), nullable=True)
    )
    op.add_column("couriers", sa.Column("insurance_expires_on", sa.Date(), nullable=True))

    op.drop_constraint(op.f("ck_couriers_plate_number_motor_only"), "couriers", type_="check")
    op.create_check_constraint(
        op.f("ck_couriers_plate_number_motor_only"),
        "couriers",
        f"plate_number IS NULL OR vehicle_type::text IN {MOTOR}",
    )
    op.create_check_constraint(
        op.f("ck_couriers_insurance_motor_only"),
        "couriers",
        "(insurance_policy_number IS NULL AND insurance_expires_on IS NULL) "
        f"OR vehicle_type::text IN {MOTOR}",
    )


def downgrade() -> None:
    # The enum values stay: Postgres cannot drop a value from an enum type.
    op.drop_constraint(op.f("ck_couriers_insurance_motor_only"), "couriers", type_="check")
    op.drop_constraint(op.f("ck_couriers_plate_number_motor_only"), "couriers", type_="check")
    op.create_check_constraint(
        op.f("ck_couriers_plate_number_motor_only"),
        "couriers",
        f"plate_number IS NULL OR vehicle_type IN {MOTOR_BEFORE}",
    )
    op.drop_column("couriers", "insurance_expires_on")
    op.drop_column("couriers", "insurance_policy_number")
