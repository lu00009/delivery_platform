import uuid
from collections.abc import Sequence

from sqlalchemy import Row, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.icons import IconKey
from app.modules.catalog.models import (
    MenuSection,
    PlatformCategory,
    Product,
    ProductOption,
    ProductOptionGroup,
)
from app.modules.merchants.models import Merchant, MerchantCategory


async def add[T: (PlatformCategory, MenuSection, Product, ProductOptionGroup, ProductOption)](
    session: AsyncSession, row: T
) -> T:
    session.add(row)
    await session.flush()
    return row


async def save(session: AsyncSession) -> None:
    await session.flush()


async def remove(
    session: AsyncSession,
    row: PlatformCategory | MenuSection | Product | ProductOptionGroup | ProductOption,
) -> None:
    await session.delete(row)
    await session.flush()


# ---------------------------------------------------------------------------
# Platform categories


async def get_category(
    session: AsyncSession, category_id: uuid.UUID, *, for_update: bool = False
) -> PlatformCategory | None:
    statement = select(PlatformCategory).where(PlatformCategory.id == category_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def category_slug_exists(
    session: AsyncSession, slug: str, *, exclude_id: uuid.UUID | None = None
) -> bool:
    statement = select(PlatformCategory.id).where(PlatformCategory.slug == slug)
    if exclude_id is not None:
        statement = statement.where(PlatformCategory.id != exclude_id)
    return await session.scalar(statement) is not None


async def list_categories(
    session: AsyncSession,
    *,
    merchant_category: MerchantCategory | None,
    active_only: bool,
    limit: int | None = None,
    offset: int = 0,
) -> list[PlatformCategory]:
    statement = select(PlatformCategory).order_by(
        PlatformCategory.sort_order, PlatformCategory.name_en, PlatformCategory.id
    )
    if merchant_category is not None:
        statement = statement.where(PlatformCategory.merchant_category == merchant_category)
    if active_only:
        statement = statement.where(PlatformCategory.is_active.is_(True))
    if limit is not None:
        statement = statement.limit(limit).offset(offset)
    return list(await session.scalars(statement))


async def category_ancestor_ids(session: AsyncSession, category_id: uuid.UUID) -> set[uuid.UUID]:
    """``category_id`` and every ancestor of it (walks parent_id up to the root)."""
    tree = (
        select(PlatformCategory.id, PlatformCategory.parent_id)
        .where(PlatformCategory.id == category_id)
        .cte("ancestors", recursive=True)
    )
    tree = tree.union(
        select(PlatformCategory.id, PlatformCategory.parent_id).join(
            tree, PlatformCategory.id == tree.c.parent_id
        )
    )
    return set(await session.scalars(select(tree.c.id)))


async def category_in_use(session: AsyncSession, category_id: uuid.UUID) -> dict[str, bool]:
    has_children = await session.scalar(
        select(exists().where(PlatformCategory.parent_id == category_id))
    )
    has_products = await session.scalar(
        select(exists().where(Product.platform_category_id == category_id))
    )
    return {"has_children": bool(has_children), "has_products": bool(has_products)}


# ---------------------------------------------------------------------------
# Menu sections


async def get_section(
    session: AsyncSession, merchant_id: uuid.UUID, section_id: uuid.UUID
) -> MenuSection | None:
    return await session.scalar(
        select(MenuSection).where(
            MenuSection.id == section_id, MenuSection.merchant_id == merchant_id
        )
    )


async def list_sections(session: AsyncSession, merchant_id: uuid.UUID) -> list[MenuSection]:
    result = await session.scalars(
        select(MenuSection)
        .where(MenuSection.merchant_id == merchant_id)
        .order_by(MenuSection.sort_order, MenuSection.created_at, MenuSection.id)
    )
    return list(result)


async def section_has_products(session: AsyncSession, section_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(exists().where(Product.section_id == section_id))))


# ---------------------------------------------------------------------------
# Products


async def get_product(
    session: AsyncSession,
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Product | None:
    statement = select(Product).where(Product.id == product_id, Product.merchant_id == merchant_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def list_products(
    session: AsyncSession,
    merchant_id: uuid.UUID,
    *,
    section_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[Product]:
    statement = (
        select(Product)
        .join(MenuSection, MenuSection.id == Product.section_id)
        .where(Product.merchant_id == merchant_id)
        .order_by(
            MenuSection.sort_order,
            MenuSection.id,
            Product.sort_order,
            Product.name,
            Product.id,
        )
        .limit(limit)
        .offset(offset)
    )
    if section_id is not None:
        statement = statement.where(Product.section_id == section_id)
    return list(await session.scalars(statement))


async def icon_sources(
    session: AsyncSession, product_ids: Sequence[uuid.UUID]
) -> list[Row[uuid.UUID, str, IconKey | None, MerchantCategory]]:
    """(product id, section name, platform category icon, merchant category) per product."""
    if not product_ids:
        return []
    result = await session.execute(
        select(Product.id, MenuSection.name, PlatformCategory.icon_key, Merchant.category)
        .join(MenuSection, MenuSection.id == Product.section_id)
        .join(Merchant, Merchant.id == Product.merchant_id)
        .outerjoin(PlatformCategory, PlatformCategory.id == Product.platform_category_id)
        .where(Product.id.in_(product_ids))
    )
    return list(result.all())


async def lock_products(
    session: AsyncSession, merchant_id: uuid.UUID, product_ids: Sequence[uuid.UUID]
) -> list[uuid.UUID]:
    """Lock the merchant's products among ``product_ids``; returns the ids found.

    Rows are locked in id order, so two bulk updates cannot deadlock.
    """
    result = await session.scalars(
        select(Product.id)
        .where(Product.merchant_id == merchant_id, Product.id.in_(product_ids))
        .order_by(Product.id)
        .with_for_update()
    )
    return list(result)


async def set_availability(
    session: AsyncSession,
    merchant_id: uuid.UUID,
    product_ids: Sequence[uuid.UUID],
    *,
    is_available: bool,
) -> None:
    await session.execute(
        update(Product)
        .where(Product.merchant_id == merchant_id, Product.id.in_(product_ids))
        .values(is_available=is_available)
        .execution_options(synchronize_session="fetch")
    )


# ---------------------------------------------------------------------------
# Option groups and options


async def get_option_group(
    session: AsyncSession, merchant_id: uuid.UUID, group_id: uuid.UUID
) -> ProductOptionGroup | None:
    """The group only if its product belongs to ``merchant_id``."""
    return await session.scalar(
        select(ProductOptionGroup)
        .join(Product, Product.id == ProductOptionGroup.product_id)
        .where(ProductOptionGroup.id == group_id, Product.merchant_id == merchant_id)
    )


async def get_option(
    session: AsyncSession, merchant_id: uuid.UUID, option_id: uuid.UUID
) -> ProductOption | None:
    """The option only if its product belongs to ``merchant_id``."""
    return await session.scalar(
        select(ProductOption)
        .join(ProductOptionGroup, ProductOptionGroup.id == ProductOption.group_id)
        .join(Product, Product.id == ProductOptionGroup.product_id)
        .where(ProductOption.id == option_id, Product.merchant_id == merchant_id)
    )


async def list_option_groups(
    session: AsyncSession, product_ids: Sequence[uuid.UUID]
) -> list[ProductOptionGroup]:
    if not product_ids:
        return []
    result = await session.scalars(
        select(ProductOptionGroup)
        .where(ProductOptionGroup.product_id.in_(product_ids))
        .order_by(
            ProductOptionGroup.sort_order, ProductOptionGroup.created_at, ProductOptionGroup.id
        )
    )
    return list(result)


async def list_options(
    session: AsyncSession, group_ids: Sequence[uuid.UUID], *, available_only: bool = False
) -> list[ProductOption]:
    if not group_ids:
        return []
    statement = (
        select(ProductOption)
        .where(ProductOption.group_id.in_(group_ids))
        .order_by(ProductOption.sort_order, ProductOption.created_at, ProductOption.id)
    )
    if available_only:
        statement = statement.where(ProductOption.is_available.is_(True))
    return list(await session.scalars(statement))


async def lock_siblings(
    session: AsyncSession, merchant_category: MerchantCategory, parent_id: uuid.UUID | None
) -> list[PlatformCategory]:
    """The categories directly under ``parent_id`` (roots for None), locked."""
    parent = (
        PlatformCategory.parent_id.is_(None)
        if parent_id is None
        else PlatformCategory.parent_id == parent_id
    )
    result = await session.scalars(
        select(PlatformCategory)
        .where(PlatformCategory.merchant_category == merchant_category, parent)
        .order_by(PlatformCategory.id)
        .with_for_update()
    )
    return list(result)


async def active_categories_by_slug(
    session: AsyncSession, merchant_category: MerchantCategory, slugs: Sequence[str]
) -> dict[str, uuid.UUID]:
    """Active categories for ``merchant_category`` among ``slugs``: slug -> id."""
    if not slugs:
        return {}
    result = await session.execute(
        select(PlatformCategory.slug, PlatformCategory.id).where(
            PlatformCategory.slug.in_(slugs),
            PlatformCategory.is_active.is_(True),
            PlatformCategory.merchant_category == merchant_category,
        )
    )
    return {slug: category_id for slug, category_id in result.all()}


async def product_names_by_section(
    session: AsyncSession, merchant_id: uuid.UUID
) -> set[tuple[uuid.UUID, str]]:
    """(section id, lowercased product name) of every product of the merchant."""
    result = await session.execute(
        select(Product.section_id, func.lower(Product.name)).where(
            Product.merchant_id == merchant_id
        )
    )
    return {(section_id, name) for section_id, name in result.all()}


async def add_all(session: AsyncSession, rows: Sequence[MenuSection | Product]) -> None:
    session.add_all(rows)
    await session.flush()
