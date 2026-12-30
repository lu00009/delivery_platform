"""add landmarks

Revision ID: f2b4d6e8a0c1
Revises: e1a3c5d7f9b0
Create Date: 2026-12-30 11:00:00+00:00

A new table only, so the previous release keeps working with it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "f2b4d6e8a0c1"
down_revision: str | None = "e1a3c5d7f9b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = (
    "university",
    "school",
    "hospital",
    "bus_station",
    "train_station",
    "hotel",
    "market",
    "government_office",
    "bank",
    "place_of_worship",
    "area",
    "other",
)


def upgrade() -> None:
    op.create_table(
        "landmarks",
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("name_am", sa.String(length=120), nullable=True),
        sa.Column("name_om", sa.String(length=120), nullable=True),
        sa.Column(
            "aliases",
            postgresql.ARRAY(sa.String(length=120)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("category", sa.Enum(*CATEGORIES, name="landmark_category"), nullable=False),
        sa.Column(
            "location",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("needs_verification", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_landmarks")),
    )
    op.create_index("ix_landmarks_location", "landmarks", ["location"], postgresql_using="gist")
    op.create_index(
        "ix_landmarks_search_text_trgm",
        "landmarks",
        ["search_text"],
        postgresql_using="gin",
        postgresql_ops={"search_text": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_table("landmarks")
    sa.Enum(name="landmark_category").drop(op.get_bind())
