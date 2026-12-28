"""Product catalog: platform categories (admins) and merchant menus (merchant staff).

Merchant endpoints are open to the merchant's owner and staff (rows in
``merchant_staff``). Anyone else gets the same 404 ``MERCHANT_NOT_FOUND`` as
an unknown merchant, and another merchant's section, product, option group or
option is a 404 too, so ids of other merchants' data are never confirmed.

Writes to a product, its option groups or its options lock the product row
(``SELECT ... FOR UPDATE``), so two staff members editing the same product
are serialised. A product import locks the merchant row, so two imports of
the same merchant run one after the other. Changes to the category tree take a transaction-level
advisory lock, so two admins cannot build a cycle between them.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.core.storage import Storage
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.catalog import repository
from app.modules.catalog.errors import (
    CategoryIconRequired,
    CategoryInUse,
    CategoryNotFound,
    CategoryReorderMismatch,
    CategorySlugTaken,
    InvalidParentCategory,
    InvalidPlatformCategory,
    InvalidSelectionRange,
    OptionGroupNotFound,
    OptionNotFound,
    ProductImportInvalid,
    ProductNotFound,
    SectionNotEmpty,
    SectionNotFound,
)
from app.modules.catalog.icons import (
    MERCHANT_CATEGORY_DEFAULTS,
    ProductIcon,
    product_icon,
    suggest_category_icon,
)
from app.modules.catalog.models import (
    MenuSection,
    PlatformCategory,
    Product,
    ProductOption,
    ProductOptionGroup,
)
from app.modules.catalog.schemas import (
    AvailabilityIn,
    BulkAvailabilityIn,
    BulkAvailabilityOut,
    CategoryAdminOut,
    CategoryCreateIn,
    CategoryReorderIn,
    CategoryTreeListOut,
    CategoryTreeOut,
    CategoryUpdateIn,
    OptionCreateIn,
    OptionGroupCreateIn,
    OptionGroupOut,
    OptionGroupUpdateIn,
    OptionOut,
    OptionUpdateIn,
    ProductCreateIn,
    ProductImportIn,
    ProductImportOut,
    ProductOut,
    ProductUpdateIn,
    SectionCreateIn,
    SectionListOut,
    SectionOut,
    SectionUpdateIn,
)
from app.modules.idempotency import service as idempotency
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants.errors import MerchantNotFound
from app.modules.merchants.models import Merchant, MerchantCategory
from app.modules.uploads import service as uploads_service
from app.modules.uploads.models import UploadPurpose
from app.modules.uploads.thumbnails import thumbnail_url
from app.modules.users.models import User

AUDIT_ENTITY_TYPE = "platform_category"
IMPORT_IDEMPOTENCY_SCOPE = "catalog.product_import"
# Any constant works; it only has to be the same for every tree change.
CATEGORY_TREE_LOCK_KEY = 7_401_001


# ---------------------------------------------------------------------------
# Output


def _category_admin_out(category: PlatformCategory) -> CategoryAdminOut:
    return CategoryAdminOut(
        id=category.id,
        parent_id=category.parent_id,
        name_en=category.name_en,
        name_am=category.name_am,
        name_om=category.name_om,
        slug=category.slug,
        merchant_category=category.merchant_category,
        is_active=category.is_active,
        sort_order=category.sort_order,
        icon_key=category.icon_key,
        created_at=category.created_at,
        updated_at=category.updated_at,
    )


def _section_out(section: MenuSection) -> SectionOut:
    return SectionOut(
        id=section.id,
        name=section.name,
        sort_order=section.sort_order,
        created_at=section.created_at,
        updated_at=section.updated_at,
    )


def _option_out(option: ProductOption) -> OptionOut:
    return OptionOut(
        id=option.id,
        name=option.name,
        price_delta_santim=option.price_delta_santim,
        is_available=option.is_available,
        sort_order=option.sort_order,
    )


def _group_out(group: ProductOptionGroup, options: Sequence[ProductOption]) -> OptionGroupOut:
    return OptionGroupOut(
        id=group.id,
        name=group.name,
        min_select=group.min_select,
        max_select=group.max_select,
        required=group.required,
        sort_order=group.sort_order,
        options=[_option_out(o) for o in options],
    )


async def load_option_groups(
    session: AsyncSession, product_ids: Sequence[uuid.UUID], *, available_options_only: bool
) -> dict[uuid.UUID, list[OptionGroupOut]]:
    """Option groups (with their options) per product id, in two queries."""
    groups = await repository.list_option_groups(session, product_ids)
    options = await repository.list_options(
        session, [g.id for g in groups], available_only=available_options_only
    )
    options_by_group: dict[uuid.UUID, list[ProductOption]] = defaultdict(list)
    for option in options:
        options_by_group[option.group_id].append(option)
    result: dict[uuid.UUID, list[OptionGroupOut]] = defaultdict(list)
    for group in groups:
        result[group.product_id].append(_group_out(group, options_by_group[group.id]))
    return result


def image_urls(storage: Storage, keys: Sequence[str]) -> list[str]:
    return [storage.public_url(key) for key in keys]


def first_thumbnail_url(storage: Storage, keys: Sequence[str]) -> str | None:
    """What lists show for a product: its first photo, small when there is a small copy."""
    return thumbnail_url(storage, keys[0]) if keys else None


async def load_product_icons(
    session: AsyncSession, products: Sequence[Product]
) -> dict[uuid.UUID, ProductIcon]:
    """The icon of each product (see ``icons.py``), in one query."""
    chosen = {p.id: (p.icon_key, p.name) for p in products}
    return {
        product_id: product_icon(
            chosen=chosen[product_id][0],
            product_name=chosen[product_id][1],
            section_name=section_name,
            category_icon=category_icon,
            merchant_category=merchant_category,
        )
        for product_id, section_name, category_icon, merchant_category in (
            await repository.icon_sources(session, list(chosen))
        )
    }


def _product_out(
    storage: Storage, product: Product, groups: list[OptionGroupOut], icon: ProductIcon
) -> ProductOut:
    return ProductOut(
        id=product.id,
        merchant_id=product.merchant_id,
        section_id=product.section_id,
        platform_category_id=product.platform_category_id,
        name=product.name,
        description=product.description,
        price_santim=product.price_santim,
        image_keys=list(product.image_keys),
        image_urls=image_urls(storage, product.image_keys),
        thumbnail_url=first_thumbnail_url(storage, product.image_keys),
        icon_key=icon.icon_key,
        suggested_icon_key=icon.suggested,
        icon_is_auto=product.icon_key is None,
        is_available=product.is_available,
        stock_qty=product.stock_qty,
        requires_prescription=product.requires_prescription,
        is_active=product.is_active,
        sort_order=product.sort_order,
        option_groups=groups,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


async def _products_out(
    session: AsyncSession, storage: Storage, products: Sequence[Product]
) -> list[ProductOut]:
    groups = await load_option_groups(
        session, [p.id for p in products], available_options_only=False
    )
    icons = await load_product_icons(session, products)
    return [_product_out(storage, p, groups.get(p.id, []), icons[p.id]) for p in products]


async def _one_product_out(session: AsyncSession, storage: Storage, product: Product) -> ProductOut:
    return (await _products_out(session, storage, [product]))[0]


# ---------------------------------------------------------------------------
# Lookups


async def _get_merchant(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, *, for_update: bool = False
) -> Merchant:
    merchant = await merchants_repository.get_for_member(
        session, user.id, merchant_id, for_update=for_update
    )
    if merchant is None:
        raise MerchantNotFound()
    return merchant


async def _get_section(
    session: AsyncSession, merchant_id: uuid.UUID, section_id: uuid.UUID
) -> MenuSection:
    section = await repository.get_section(session, merchant_id, section_id)
    if section is None:
        raise SectionNotFound()
    return section


async def _get_product(
    session: AsyncSession,
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Product:
    product = await repository.get_product(session, merchant_id, product_id, for_update=for_update)
    if product is None:
        raise ProductNotFound()
    return product


async def _get_group_locked(
    session: AsyncSession, merchant_id: uuid.UUID, group_id: uuid.UUID
) -> ProductOptionGroup:
    """The group, with its product row locked."""
    group = await repository.get_option_group(session, merchant_id, group_id)
    if group is None:
        raise OptionGroupNotFound()
    await _get_product(session, merchant_id, group.product_id, for_update=True)
    return group


async def _get_option_locked(
    session: AsyncSession, merchant_id: uuid.UUID, option_id: uuid.UUID
) -> ProductOption:
    """The option, with its product row locked."""
    option = await repository.get_option(session, merchant_id, option_id)
    if option is None:
        raise OptionNotFound()
    await _get_group_locked(session, merchant_id, option.group_id)
    return option


# ---------------------------------------------------------------------------
# Platform categories: admin


async def _lock_category_tree(session: AsyncSession) -> None:
    await session.execute(select(func.pg_advisory_xact_lock(CATEGORY_TREE_LOCK_KEY)))


async def _check_parent(
    session: AsyncSession,
    parent_id: uuid.UUID,
    merchant_category: MerchantCategory,
    *,
    child_id: uuid.UUID | None = None,
) -> None:
    parent = await repository.get_category(session, parent_id)
    if parent is None:
        raise InvalidParentCategory(details={"reason": "not_found"})
    if parent.merchant_category is not merchant_category:
        raise InvalidParentCategory(details={"reason": "merchant_category_mismatch"})
    if child_id is not None and child_id in await repository.category_ancestor_ids(
        session, parent_id
    ):
        raise InvalidParentCategory(details={"reason": "cycle"})


def _audit_snapshot(category: PlatformCategory) -> dict[str, Any]:
    return _category_admin_out(category).model_dump(
        mode="json", exclude={"created_at", "updated_at"}
    )


def _ensure_icon(category: PlatformCategory, *, icon_sent: bool) -> None:
    """An active category always has an icon: 422 if null was sent, else one is picked."""
    if not category.is_active or category.icon_key is not None:
        return
    if icon_sent:
        raise CategoryIconRequired()
    category.icon_key = suggest_category_icon(
        (category.name_en, category.name_am, category.name_om), category.merchant_category
    )


async def list_categories_for_admin(
    session: AsyncSession, page: PageParams, *, merchant_category: MerchantCategory | None
) -> Page[CategoryAdminOut]:
    rows = await repository.list_categories(
        session,
        merchant_category=merchant_category,
        active_only=False,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([_category_admin_out(c) for c in rows])


async def get_category_for_admin(session: AsyncSession, category_id: uuid.UUID) -> CategoryAdminOut:
    category = await repository.get_category(session, category_id)
    if category is None:
        raise CategoryNotFound()
    return _category_admin_out(category)


async def create_category(
    session: AsyncSession, actor: AdminActor, data: CategoryCreateIn
) -> CategoryAdminOut:
    await _lock_category_tree(session)
    if await repository.category_slug_exists(session, data.slug):
        raise CategorySlugTaken()
    if data.parent_id is not None:
        await _check_parent(session, data.parent_id, data.merchant_category)
    category = PlatformCategory(**data.model_dump())
    _ensure_icon(category, icon_sent="icon_key" in data.model_fields_set)
    await repository.add(session, category)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.create",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=category.id,
        before=None,
        after=_audit_snapshot(category),
    )
    return _category_admin_out(category)


async def update_category(
    session: AsyncSession, actor: AdminActor, category_id: uuid.UUID, data: CategoryUpdateIn
) -> CategoryAdminOut:
    await _lock_category_tree(session)
    category = await repository.get_category(session, category_id, for_update=True)
    if category is None:
        raise CategoryNotFound()
    fields = data.model_dump(exclude_unset=True)
    if "slug" in fields and await repository.category_slug_exists(
        session, fields["slug"], exclude_id=category.id
    ):
        raise CategorySlugTaken()
    if fields.get("parent_id") is not None:
        await _check_parent(
            session, fields["parent_id"], category.merchant_category, child_id=category.id
        )
    before = _audit_snapshot(category)
    for name, value in fields.items():
        setattr(category, name, value)
    _ensure_icon(category, icon_sent="icon_key" in fields)
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.update",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=category.id,
        before=before,
        after=_audit_snapshot(category),
    )
    return _category_admin_out(category)


async def reorder_categories(
    session: AsyncSession, actor: AdminActor, data: CategoryReorderIn
) -> list[CategoryAdminOut]:
    """Give the siblings ``sort_order`` 0, 1, 2... in the order sent. Audited per change.

    422 ``CATEGORY_REORDER_MISMATCH`` unless ``ordered_ids`` holds every
    category under the parent exactly once.
    """
    await _lock_category_tree(session)
    siblings = {
        c.id: c
        for c in await repository.lock_siblings(session, data.merchant_category, data.parent_id)
    }
    if len(data.ordered_ids) != len(set(data.ordered_ids)) or set(data.ordered_ids) != set(
        siblings
    ):
        raise CategoryReorderMismatch(details={"expected_ids": sorted(str(i) for i in siblings)})
    changed = []
    for position, category_id in enumerate(data.ordered_ids):
        category = siblings[category_id]
        if category.sort_order != position:
            changed.append((category, category.sort_order))
            category.sort_order = position
    await repository.save(session)
    for category, old_position in changed:
        await record_admin_action(
            session,
            actor,
            action=f"{AUDIT_ENTITY_TYPE}.reorder",
            entity_type=AUDIT_ENTITY_TYPE,
            entity_id=category.id,
            before={"sort_order": old_position},
            after={"sort_order": category.sort_order},
        )
    return [_category_admin_out(siblings[i]) for i in data.ordered_ids]


async def delete_category(session: AsyncSession, actor: AdminActor, category_id: uuid.UUID) -> None:
    """Only a category without subcategories or products; deactivate it otherwise."""
    await _lock_category_tree(session)
    category = await repository.get_category(session, category_id, for_update=True)
    if category is None:
        raise CategoryNotFound()
    usage = await repository.category_in_use(session, category.id)
    if any(usage.values()):
        raise CategoryInUse(details=usage)
    before = _audit_snapshot(category)
    await repository.remove(session, category)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.delete",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=category_id,
        before=before,
        after=None,
    )


# ---------------------------------------------------------------------------
# Platform categories: public


async def category_tree(
    session: AsyncSession, *, merchant_category: MerchantCategory | None
) -> CategoryTreeListOut:
    """Active categories as a tree. A subcategory of an inactive category is hidden too."""
    rows = await repository.list_categories(
        session, merchant_category=merchant_category, active_only=True
    )
    children: dict[uuid.UUID | None, list[PlatformCategory]] = defaultdict(list)
    for row in rows:  # already in sort order
        children[row.parent_id].append(row)

    def build(category: PlatformCategory) -> CategoryTreeOut:
        return CategoryTreeOut(
            id=category.id,
            slug=category.slug,
            name_en=category.name_en,
            name_am=category.name_am,
            name_om=category.name_om,
            merchant_category=category.merchant_category,
            sort_order=category.sort_order,
            icon_key=category.icon_key or MERCHANT_CATEGORY_DEFAULTS[category.merchant_category],
            children=[build(child) for child in children[category.id]],
        )

    # Only roots start a tree, so an active child of an inactive parent is unreachable.
    return CategoryTreeListOut(items=[build(root) for root in children[None]])


# ---------------------------------------------------------------------------
# Menu sections


async def list_sections(
    session: AsyncSession, user: User, merchant_id: uuid.UUID
) -> SectionListOut:
    merchant = await _get_merchant(session, user, merchant_id)
    sections = await repository.list_sections(session, merchant.id)
    return SectionListOut(items=[_section_out(s) for s in sections])


async def create_section(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, data: SectionCreateIn
) -> SectionOut:
    merchant = await _get_merchant(session, user, merchant_id)
    section = await repository.add(
        session, MenuSection(merchant_id=merchant.id, **data.model_dump())
    )
    return _section_out(section)


async def update_section(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID,
    section_id: uuid.UUID,
    data: SectionUpdateIn,
) -> SectionOut:
    merchant = await _get_merchant(session, user, merchant_id)
    section = await _get_section(session, merchant.id, section_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(section, name, value)
    await repository.save(session)
    return _section_out(section)


async def delete_section(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, section_id: uuid.UUID
) -> None:
    """Only an empty section (409 ``SECTION_NOT_EMPTY`` otherwise)."""
    merchant = await _get_merchant(session, user, merchant_id)
    section = await _get_section(session, merchant.id, section_id)
    if await repository.section_has_products(session, section.id):
        raise SectionNotEmpty()
    await repository.remove(session, section)


# ---------------------------------------------------------------------------
# Products


async def _check_platform_category(
    session: AsyncSession, merchant: Merchant, category_id: uuid.UUID
) -> None:
    category = await repository.get_category(session, category_id)
    if (
        category is None
        or not category.is_active
        or category.merchant_category is not merchant.category
    ):
        raise InvalidPlatformCategory(details={"platform_category_id": str(category_id)})


async def _check_new_images(
    session: AsyncSession, user: User, keys: Sequence[str], existing: Sequence[str] = ()
) -> None:
    """Images not already on the product must be the caller's confirmed product_image uploads."""
    for key in keys:
        if key not in existing:
            await uploads_service.require_confirmed(session, user, key, UploadPurpose.PRODUCT_IMAGE)


async def list_products(
    session: AsyncSession,
    storage: Storage,
    user: User,
    merchant_id: uuid.UUID,
    page: PageParams,
    *,
    section_id: uuid.UUID | None,
) -> Page[ProductOut]:
    """Every product of the merchant, inactive and unavailable ones included."""
    merchant = await _get_merchant(session, user, merchant_id)
    rows = await repository.list_products(
        session, merchant.id, section_id=section_id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build(await _products_out(session, storage, rows))


async def get_product(
    session: AsyncSession,
    storage: Storage,
    user: User,
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
) -> ProductOut:
    merchant = await _get_merchant(session, user, merchant_id)
    return await _one_product_out(
        session, storage, await _get_product(session, merchant.id, product_id)
    )


async def create_product(
    session: AsyncSession,
    storage: Storage,
    user: User,
    merchant_id: uuid.UUID,
    data: ProductCreateIn,
) -> ProductOut:
    merchant = await _get_merchant(session, user, merchant_id)
    await _get_section(session, merchant.id, data.section_id)
    if data.platform_category_id is not None:
        await _check_platform_category(session, merchant, data.platform_category_id)
    await _check_new_images(session, user, data.image_keys)
    product = await repository.add(session, Product(merchant_id=merchant.id, **data.model_dump()))
    return await _one_product_out(session, storage, product)


async def update_product(
    session: AsyncSession,
    storage: Storage,
    user: User,
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    data: ProductUpdateIn,
) -> ProductOut:
    merchant = await _get_merchant(session, user, merchant_id)
    product = await _get_product(session, merchant.id, product_id, for_update=True)
    fields = data.model_dump(exclude_unset=True)
    if "section_id" in fields:
        await _get_section(session, merchant.id, fields["section_id"])
    if fields.get("platform_category_id") is not None:
        await _check_platform_category(session, merchant, fields["platform_category_id"])
    if "image_keys" in fields:
        await _check_new_images(session, user, fields["image_keys"], product.image_keys)
    for name, value in fields.items():
        setattr(product, name, value)
    await repository.save(session)
    return await _one_product_out(session, storage, product)


async def delete_product(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, product_id: uuid.UUID
) -> None:
    """Deletes the product with its option groups and options."""
    merchant = await _get_merchant(session, user, merchant_id)
    product = await _get_product(session, merchant.id, product_id, for_update=True)
    await repository.remove(session, product)


async def set_availability(
    session: AsyncSession,
    storage: Storage,
    user: User,
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    data: AvailabilityIn,
) -> ProductOut:
    merchant = await _get_merchant(session, user, merchant_id)
    product = await _get_product(session, merchant.id, product_id, for_update=True)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(product, name, value)
    await repository.save(session)
    return await _one_product_out(session, storage, product)


async def bulk_set_availability(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, data: BulkAvailabilityIn
) -> BulkAvailabilityOut:
    """All or nothing: one unknown (or another merchant's) id changes nothing (404)."""
    merchant = await _get_merchant(session, user, merchant_id)
    found = set(await repository.lock_products(session, merchant.id, data.product_ids))
    missing = [str(pid) for pid in data.product_ids if pid not in found]
    if missing:
        raise ProductNotFound(details={"missing": missing})
    await repository.set_availability(
        session, merchant.id, data.product_ids, is_available=data.is_available
    )
    return BulkAvailabilityOut(product_ids=data.product_ids, is_available=data.is_available)


def _section_key(name: str) -> str:
    return name.strip().casefold()


async def import_products(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID,
    data: ProductImportIn,
    idempotency_key: str,
    now: datetime,
) -> ProductImportOut:
    """Create every row's product, or none: any invalid row fails the whole import.

    Rows name their section; sections that do not exist yet (compared without
    case) are created. A row is invalid when its category is unknown, inactive
    or for another kind of merchant, when the file repeats a product name in
    a section, or when the section already has a product of that name (so
    importing the same file twice is refused). Errors list every bad row.
    """
    claim = await idempotency.begin(
        session,
        user_id=user.id,
        scope=IMPORT_IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload={"merchant_id": str(merchant_id), **data.model_dump(mode="json")},
        now=now,
    )
    if claim.replay is not None:
        return ProductImportOut.model_validate(claim.replay)

    merchant = await _get_merchant(session, user, merchant_id, for_update=True)
    sections = {
        _section_key(s.name): s for s in await repository.list_sections(session, merchant.id)
    }
    slugs = sorted({row.platform_category for row in data.rows if row.platform_category})
    categories = await repository.active_categories_by_slug(session, merchant.category, slugs)
    existing = await repository.product_names_by_section(session, merchant.id)

    errors: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for index, row in enumerate(data.rows):
        if row.platform_category and row.platform_category not in categories:
            errors.append(
                {"row": index, "field": "platform_category", "code": "invalid_platform_category"}
            )
        key = (_section_key(row.section), row.name.casefold())
        if key in seen:
            errors.append({"row": index, "field": "name", "code": "duplicate_in_file"})
        seen.add(key)
        section = sections.get(key[0])
        if section is not None and (section.id, row.name.lower()) in existing:
            errors.append({"row": index, "field": "name", "code": "product_exists"})
    if errors:
        raise ProductImportInvalid(details={"rows": errors})

    next_sort = max((s.sort_order for s in sections.values()), default=-1) + 1
    created_sections: list[MenuSection] = []
    for row in data.rows:
        section_key = _section_key(row.section)
        if section_key not in sections:
            section = MenuSection(merchant_id=merchant.id, name=row.section, sort_order=next_sort)
            next_sort += 1
            sections[section_key] = section
            created_sections.append(section)
    await repository.add_all(session, created_sections)

    products = [
        Product(
            merchant_id=merchant.id,
            section_id=sections[_section_key(row.section)].id,
            platform_category_id=categories[row.platform_category]
            if row.platform_category
            else None,
            name=row.name,
            description=row.description,
            price_santim=row.price_santim,
            stock_qty=row.stock_qty,
            is_available=row.is_available,
            requires_prescription=row.requires_prescription,
            sort_order=row.sort_order,
        )
        for row in data.rows
    ]
    await repository.add_all(session, products)

    out = ProductImportOut(
        created_count=len(products),
        product_ids=[p.id for p in products],
        sections_created=[_section_out(s) for s in created_sections],
    )
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out


# ---------------------------------------------------------------------------
# Option groups and options


def _check_selection(min_select: int, max_select: int, required: bool) -> None:
    if min_select > max_select or required != (min_select >= 1):
        raise InvalidSelectionRange(
            details={"min_select": min_select, "max_select": max_select, "required": required}
        )


async def _group_out_with_options(
    session: AsyncSession, group: ProductOptionGroup
) -> OptionGroupOut:
    options = await repository.list_options(session, [group.id])
    return _group_out(group, options)


async def create_option_group(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    data: OptionGroupCreateIn,
) -> OptionGroupOut:
    merchant = await _get_merchant(session, user, merchant_id)
    product = await _get_product(session, merchant.id, product_id, for_update=True)
    _check_selection(data.min_select, data.max_select, data.required)
    group = await repository.add(
        session,
        ProductOptionGroup(product_id=product.id, **data.model_dump(exclude={"options"})),
    )
    for option in data.options:
        await repository.add(session, ProductOption(group_id=group.id, **option.model_dump()))
    return await _group_out_with_options(session, group)


async def update_option_group(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID,
    group_id: uuid.UUID,
    data: OptionGroupUpdateIn,
) -> OptionGroupOut:
    merchant = await _get_merchant(session, user, merchant_id)
    group = await _get_group_locked(session, merchant.id, group_id)
    fields = data.model_dump(exclude_unset=True)
    _check_selection(
        fields.get("min_select", group.min_select),
        fields.get("max_select", group.max_select),
        fields.get("required", group.required),
    )
    for name, value in fields.items():
        setattr(group, name, value)
    await repository.save(session)
    return await _group_out_with_options(session, group)


async def delete_option_group(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, group_id: uuid.UUID
) -> None:
    merchant = await _get_merchant(session, user, merchant_id)
    group = await _get_group_locked(session, merchant.id, group_id)
    await repository.remove(session, group)


async def create_option(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID,
    group_id: uuid.UUID,
    data: OptionCreateIn,
) -> OptionOut:
    merchant = await _get_merchant(session, user, merchant_id)
    group = await _get_group_locked(session, merchant.id, group_id)
    option = await repository.add(session, ProductOption(group_id=group.id, **data.model_dump()))
    return _option_out(option)


async def update_option(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID,
    option_id: uuid.UUID,
    data: OptionUpdateIn,
) -> OptionOut:
    merchant = await _get_merchant(session, user, merchant_id)
    option = await _get_option_locked(session, merchant.id, option_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(option, name, value)
    await repository.save(session)
    return _option_out(option)


async def delete_option(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, option_id: uuid.UUID
) -> None:
    merchant = await _get_merchant(session, user, merchant_id)
    option = await _get_option_locked(session, merchant.id, option_id)
    await repository.remove(session, option)
