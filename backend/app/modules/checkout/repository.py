import uuid
from collections.abc import Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.cart.models import CartItem
from app.modules.catalog.models import Product
from app.modules.merchants.models import Merchant


async def lock_cart_products(session: AsyncSession, cart_id: uuid.UUID) -> None:
    """Lock every product in the cart (``SELECT ... FOR UPDATE``) until the transaction ends.

    Rows are locked in id order, so two checkouts sharing products wait for
    each other instead of deadlocking.
    """
    await session.execute(
        select(Product.id)
        .where(Product.id.in_(select(CartItem.product_id).where(CartItem.cart_id == cart_id)))
        .order_by(Product.id)
        .with_for_update()
    )


async def cart_lines(
    session: AsyncSession, cart_id: uuid.UUID
) -> list[Row[CartItem, Product, Merchant]]:
    """Every line with its product and merchant, oldest first, re-read from the database.

    ``populate_existing`` makes a product read after ``lock_cart_products``
    show the committed stock, not a copy already in the session.
    """
    result = await session.execute(
        select(CartItem, Product, Merchant)
        .join(Product, Product.id == CartItem.product_id)
        .join(Merchant, Merchant.id == CartItem.merchant_id)
        .where(CartItem.cart_id == cart_id)
        .order_by(CartItem.created_at, CartItem.id)
        .execution_options(populate_existing=True)
    )
    return list(result.all())


async def straight_line_distances_m(
    session: AsyncSession, merchant_ids: Sequence[uuid.UUID], address_id: uuid.UUID
) -> dict[uuid.UUID, float | None]:
    """Geodesic distance from each merchant to the address, metres (None without a location)."""
    if not merchant_ids:
        return {}
    drop_off = select(Address.location).where(Address.id == address_id).scalar_subquery()
    result = await session.execute(
        select(Merchant.id, func.ST_Distance(Merchant.location, drop_off)).where(
            Merchant.id.in_(merchant_ids)
        )
    )
    return {
        merchant_id: float(distance) if distance is not None else None
        for merchant_id, distance in result
    }
