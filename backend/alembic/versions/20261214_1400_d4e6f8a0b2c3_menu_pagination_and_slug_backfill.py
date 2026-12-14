"""menu pagination indexes; backfill merchant slugs

Revision ID: d4e6f8a0b2c3
Revises: c3d5e7f9a1b2
Create Date: 2026-12-14 14:00:00+00:00

Adds the indexes the paginated public menu reads in order, and gives every
merchant created before slugs existed a unique slug: its name made URL-safe,
with ``-2``, ``-3``, ... on a clash (``merchant`` for names without ASCII
letters, e.g. Amharic, which always gets a suffix).

Backward compatible: only new indexes and data in a column the previous
release already reads (it falls back to the id when the slug is null). The
backfill updates rows in batches of ``BATCH`` and never touches a slug that
is already set. The downgrade drops the indexes and leaves the slugs.
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4e6f8a0b2c3"
down_revision: str | None = "c3d5e7f9a1b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BATCH = 500
SLUG_MAX_LENGTH = 80
# Frozen copy of app.modules.merchants.service.slug_base at this revision.
_NON_SLUG_CHARS = re.compile(r"[^a-z0-9]+")
_BASE_MAX_LENGTH = SLUG_MAX_LENGTH - 7  # room for "-" and a suffix


def slug_base(name: str) -> str:
    base = _NON_SLUG_CHARS.sub("-", name.lower()).strip("-")[:_BASE_MAX_LENGTH].strip("-")
    return base or "merchant"


def unique_slug(name: str, taken: set[str]) -> str:
    base = slug_base(name)
    if base != "merchant" and base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


def backfill_slugs(connection: sa.Connection) -> int:
    """Set a unique slug on every merchant without one, oldest first. Returns the count."""
    taken = set(
        connection.scalars(sa.text("SELECT slug FROM merchants WHERE slug IS NOT NULL")).all()
    )
    done = 0
    while True:
        rows = connection.execute(
            sa.text(
                "SELECT id, name FROM merchants WHERE slug IS NULL "
                "ORDER BY created_at, id LIMIT :batch"
            ),
            {"batch": BATCH},
        ).all()
        if not rows:
            return done
        updates = []
        for merchant_id, name in rows:
            slug = unique_slug(name, taken)
            taken.add(slug)
            updates.append({"id": merchant_id, "slug": slug})
        connection.execute(
            sa.text("UPDATE merchants SET slug = :slug WHERE id = :id AND slug IS NULL"),
            updates,
        )
        done += len(updates)


def upgrade() -> None:
    op.create_index(
        "ix_products_section_menu_order", "products", ["section_id", "sort_order", "name", "id"]
    )
    op.create_index(
        "ix_products_merchant_menu_order", "products", ["merchant_id", "sort_order", "name", "id"]
    )
    backfill_slugs(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_products_merchant_menu_order", table_name="products")
    op.drop_index("ix_products_section_menu_order", table_name="products")
