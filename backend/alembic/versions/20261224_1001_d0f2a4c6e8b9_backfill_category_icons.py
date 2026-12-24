"""backfill category icons

Revision ID: d0f2a4c6e8b9
Revises: c9e1f3b5d7a8
Create Date: 2026-12-24 10:01:00+00:00

Data only, separate from the schema change. Categories are an admin-managed
list of a few dozen rows. Well-known slugs get their own icon, every other
category the default of its merchant category; admins can change them later.
Order items are left null: the API derives their icon from the stored name.
The downgrade leaves the data.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d0f2a4c6e8b9"
down_revision: str | None = "c9e1f3b5d7a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ICON_BY_SLUG = {
    "burgers": "burger",
    "pizza": "pizza",
    "ethiopian-dishes": "injera-combo",
    "drinks": "soft-drink",
    "fruits-vegetables": "fruits",
    "dairy-eggs": "dairy",
    "bakery": "bakery-bread",
    "household": "cleaning",
    "pain-relief": "medicine-otc",
    "vitamins": "vitamins",
    "personal-care": "personal-care",
    "prescription-medicines": "medicine-otc",
}


def upgrade() -> None:
    by_slug = sa.text(
        "UPDATE platform_categories SET icon_key = :icon WHERE slug = :slug AND icon_key IS NULL"
    )
    for slug, icon in ICON_BY_SLUG.items():
        op.execute(by_slug.bindparams(icon=icon, slug=slug))
    op.execute(
        "UPDATE platform_categories SET icon_key = CASE merchant_category::text "
        "WHEN 'food' THEN 'food-default' "
        "WHEN 'grocery_shop' THEN 'grocery-default' "
        "WHEN 'pharmacy' THEN 'pharmacy-default' "
        "ELSE 'item-default' END "
        "WHERE icon_key IS NULL"
    )


def downgrade() -> None:
    pass
