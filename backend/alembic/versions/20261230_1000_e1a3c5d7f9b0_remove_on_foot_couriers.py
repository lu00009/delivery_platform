"""remove on-foot couriers

Revision ID: e1a3c5d7f9b0
Revises: d0f2a4c6e8b9
Create Date: 2026-12-30 10:00:00+00:00

- Couriers with ``vehicle_type`` ``on_foot`` go back to ``draft`` (and offline)
  with a reason, so they choose a vehicle and resubmit. The column cannot be
  empty, so they get ``bicycle`` until they choose: a bicycle needs a vehicle
  photo, which they do not have yet, so they cannot resubmit without acting.
- Postgres cannot drop an enum value, so ``vehicle_type`` is recreated
  without ``on_foot``.
- ``platform_settings.parcel_on_foot_max_km`` is dropped.

Not backward compatible, as asked: the previous release reads the dropped
setting. To roll the code back, downgrade this migration first. The downgrade
restores the enum value and the column (with its old default), not which
couriers were on foot.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e1a3c5d7f9b0"
down_revision: str | None = "d0f2a4c6e8b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASON = "Please choose a vehicle type and resubmit"
VEHICLES = ("bicycle", "motorbike", "car", "bajaj")
VEHICLES_BEFORE = ("bicycle", "motorbike", "car", "on_foot", "bajaj")
MAX_DISTANCE_KM = 100


def _recreate_vehicle_type(values: tuple[str, ...]) -> None:
    op.execute("ALTER TYPE vehicle_type RENAME TO vehicle_type_old")
    sa.Enum(*values, name="vehicle_type").create(op.get_bind())
    op.execute(
        "ALTER TABLE couriers ALTER COLUMN vehicle_type TYPE vehicle_type "
        "USING vehicle_type::text::vehicle_type"
    )
    op.execute("DROP TYPE vehicle_type_old")


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE couriers SET vehicle_type = 'bicycle', status = 'draft', is_online = false, "
            "rejection_reason = :reason, updated_at = now() WHERE vehicle_type = 'on_foot'"
        ),
        {"reason": REASON},
    )
    _recreate_vehicle_type(VEHICLES)
    op.drop_constraint(
        op.f("ck_platform_settings_parcel_on_foot_max_km_range"), "platform_settings", type_="check"
    )
    op.drop_column("platform_settings", "parcel_on_foot_max_km")


def downgrade() -> None:
    op.add_column(
        "platform_settings",
        sa.Column(
            "parcel_on_foot_max_km",
            sa.Numeric(precision=5, scale=2),
            server_default="3.0",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_platform_settings_parcel_on_foot_max_km_range"),
        "platform_settings",
        f"parcel_on_foot_max_km BETWEEN 0 AND {MAX_DISTANCE_KM}",
    )
    _recreate_vehicle_type(VEHICLES_BEFORE)
