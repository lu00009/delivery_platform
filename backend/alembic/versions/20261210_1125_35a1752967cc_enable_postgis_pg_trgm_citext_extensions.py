"""enable postgis pg_trgm citext extensions

Revision ID: 35a1752967cc
Revises:
Create Date: 2026-12-10 11:25:00.000000+00:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "35a1752967cc"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS citext")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
    # postgis is deliberately not dropped. The postgis/postgis image installs it
    # (plus postgis_topology and postgis_tiger_geocoder, which depend on it) in
    # POSTGRES_DB before any migration runs, so dropping it would fail or remove
    # something this migration did not create. Upgrading again is a no-op for it.
