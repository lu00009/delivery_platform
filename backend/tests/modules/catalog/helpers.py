"""Catalog rows straight in the database, and URL helpers."""

from datetime import time
from typing import Any

from httpx import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.catalog.models import (
    MenuSection,
    PlatformCategory,
    Product,
    ProductOption,
    ProductOptionGroup,
)
from app.modules.merchants.models import (
    Merchant,
    MerchantCategory,
    MerchantHours,
    MerchantStaff,
    MerchantStaffRole,
    MerchantStatus,
)
from app.modules.users.models import User

API = "/api/v1"
ADMIN_CATEGORIES_URL = f"{API}/admin/categories"
CATEGORIES_URL = f"{API}/categories"

# Central Adama.
ADAMA = (8.5400, 39.2700)


def catalog_url(merchant_id: object, path: str) -> str:
    return f"{API}/merchants/{merchant_id}/{path}"


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


_slug_counter = iter(range(1, 1_000_000))


async def insert_merchant(
    session: AsyncSession,
    owner: User,
    *,
    name: str = "Adama Burger House",
    slug: str | None = None,
    category: MerchantCategory = MerchantCategory.FOOD,
    status: MerchantStatus = MerchantStatus.APPROVED,
    latitude: float = ADAMA[0],
    longitude: float = ADAMA[1],
    is_open: bool = True,
    hours: dict[int, tuple[time, time] | None] | None = None,
    rating_avg: float | None = None,
    rating_count: int = 0,
) -> Merchant:
    """A merchant with ``owner`` on its staff. ``hours``: weekday -> (opens, closes) or None."""
    merchant = Merchant(
        owner_user_id=owner.id,
        name=name,
        slug=slug or f"test-merchant-{next(_slug_counter)}",
        category=category,
        phone="+251911223344",
        location=point(latitude, longitude),
        address_text="Adama",
        status=status,
        is_open=is_open,
        rating_avg=rating_avg,
        rating_count=rating_count,
    )
    session.add(merchant)
    await session.flush()
    session.add(
        MerchantStaff(merchant_id=merchant.id, user_id=owner.id, role=MerchantStaffRole.OWNER)
    )
    for weekday, span in (hours or {}).items():
        session.add(
            MerchantHours(
                merchant_id=merchant.id,
                weekday=weekday,
                is_closed=span is None,
                opens_at=span[0] if span else None,
                closes_at=span[1] if span else None,
            )
        )
    await session.flush()
    return merchant


async def add_staff(session: AsyncSession, merchant: Merchant, user: User) -> None:
    session.add(
        MerchantStaff(merchant_id=merchant.id, user_id=user.id, role=MerchantStaffRole.STAFF)
    )
    await session.flush()


async def insert_section(
    session: AsyncSession, merchant: Merchant, name: str = "Burgers", sort_order: int = 0
) -> MenuSection:
    section = MenuSection(merchant_id=merchant.id, name=name, sort_order=sort_order)
    session.add(section)
    await session.flush()
    return section


async def insert_product(
    session: AsyncSession, section: MenuSection, name: str = "Classic Beef Burger", **fields: Any
) -> Product:
    values: dict[str, Any] = {"price_santim": 25000}
    values.update(fields)
    product = Product(merchant_id=section.merchant_id, section_id=section.id, name=name, **values)
    session.add(product)
    await session.flush()
    return product


async def insert_option_group(
    session: AsyncSession,
    product: Product,
    name: str = "Size",
    *,
    min_select: int = 1,
    max_select: int = 1,
    options: tuple[tuple[str, int, bool], ...] = (("Regular", 0, True), ("Large", 5000, True)),
) -> ProductOptionGroup:
    """``options``: (name, price_delta_santim, is_available)."""
    group = ProductOptionGroup(
        product_id=product.id,
        name=name,
        min_select=min_select,
        max_select=max_select,
        required=min_select >= 1,
    )
    session.add(group)
    await session.flush()
    for order, (option_name, delta, available) in enumerate(options):
        session.add(
            ProductOption(
                group_id=group.id,
                name=option_name,
                price_delta_santim=delta,
                is_available=available,
                sort_order=order,
            )
        )
    await session.flush()
    return group


async def insert_category(
    session: AsyncSession,
    slug: str,
    *,
    merchant_category: MerchantCategory = MerchantCategory.FOOD,
    parent: PlatformCategory | None = None,
    is_active: bool = True,
    sort_order: int = 0,
) -> PlatformCategory:
    category = PlatformCategory(
        slug=slug,
        name_en=slug.title(),
        name_am=f"{slug} (am)",
        name_om=f"{slug} (om)",
        merchant_category=merchant_category,
        parent_id=parent.id if parent else None,
        is_active=is_active,
        sort_order=sort_order,
    )
    session.add(category)
    await session.flush()
    return category
