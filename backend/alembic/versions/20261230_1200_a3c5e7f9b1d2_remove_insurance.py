"""remove insurance

Revision ID: a3c5e7f9b1d2
Revises: f2b4d6e8a0c1
Create Date: 2026-12-30 12:00:00+00:00

Couriers and their vehicles are checked with the driving licence and the
vehicle registration only.

- ``couriers.insurance_policy_number`` and ``insurance_expires_on`` are
  dropped, with their check constraint.
- ``courier_documents`` of type ``insurance`` are deleted. Their files stay in
  the private bucket and their ``uploads`` rows are kept: nothing links to
  them any more.
- Postgres cannot drop an enum value, so ``courier_document_type`` is
  recreated without ``insurance``.

Not backward compatible, as asked: the previous release reads the dropped
columns. To roll the code back, downgrade this migration first. The downgrade
restores the columns (empty), the constraint and the enum value, not the data.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a3c5e7f9b1d2"
down_revision: str | None = "f2b4d6e8a0c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DOCUMENTS = ("id_card", "driving_license", "vehicle_registration", "photo", "vehicle_photo")
DOCUMENTS_BEFORE = (
    "id_card",
    "driving_license",
    "vehicle_registration",
    "photo",
    "insurance",
    "vehicle_photo",
)


def _recreate_document_type(values: tuple[str, ...]) -> None:
    op.execute("ALTER TYPE courier_document_type RENAME TO courier_document_type_old")
    sa.Enum(*values, name="courier_document_type").create(op.get_bind())
    op.execute(
        "ALTER TABLE courier_documents ALTER COLUMN type TYPE courier_document_type "
        "USING type::text::courier_document_type"
    )
    op.execute("DROP TYPE courier_document_type_old")


def upgrade() -> None:
    op.drop_constraint(op.f("ck_couriers_insurance_motor_only"), "couriers", type_="check")
    op.drop_column("couriers", "insurance_expires_on")
    op.drop_column("couriers", "insurance_policy_number")
    op.execute("DELETE FROM courier_documents WHERE type::text = 'insurance'")
    _recreate_document_type(DOCUMENTS)


def downgrade() -> None:
    _recreate_document_type(DOCUMENTS_BEFORE)
    op.add_column(
        "couriers", sa.Column("insurance_policy_number", sa.String(length=50), nullable=True)
    )
    op.add_column("couriers", sa.Column("insurance_expires_on", sa.Date(), nullable=True))
    op.create_check_constraint(
        op.f("ck_couriers_insurance_motor_only"),
        "couriers",
        "(insurance_policy_number IS NULL AND insurance_expires_on IS NULL) "
        "OR vehicle_type::text IN ('motorbike', 'car', 'bajaj')",
    )
