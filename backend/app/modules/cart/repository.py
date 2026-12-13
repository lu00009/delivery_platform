import uuid
from collections.abc import Sequence

from sqlalchemy import Row, Select, delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.browse.repository import LocalNow, is_open_now
from app.modules.cart.models import ACTIVE_CART_PREDICATE, Cart, CartItem, CartStatus
from app.modules.catalog.models import Product
from app.modules.merchants.models import Merchant


def _active_cart(user_id: uuid.UUID) -> Select[Cart]:
    return select(Cart).where(Cart.user_id == user_id, Cart.status == CartStatus.ACTIVE)


async def get_active_cart(session: AsyncSession, user_id: uuid.UUID) -> Cart | None:
    return await session.scalar(_active_cart(user_id))


async def lock_active_cart(session: AsyncSession, user_id: uuid.UUID) -> Cart | None:
    """The user's active cart, locked (``SELECT ... FOR UPDATE``), or None."""
    return await session.scalar(
        _active_cart(user_id).with_for_update().execution_options(populate_existing=True)
    )


async def lock_or_create_active_cart(session: AsyncSession, user_id: uuid.UUID) -> Cart:
    """The user's active cart, created if missing, locked.

    ``ON CONFLICT DO NOTHING`` on the partial unique index makes two concurrent
    first adds end up with the same cart.
    """
    await session.execute(
        insert(Cart)
        .values(id=uuid7(), user_id=user_id, status=CartStatus.ACTIVE)
        .on_conflict_do_nothing(
            # A literal predicate, as in the index: a bound parameter does not
            # always let PostgreSQL match the partial index.
            index_elements=[Cart.user_id],
            index_where=text(ACTIVE_CART_PREDICATE),
        )
    )
    cart = await lock_active_cart(session, user_id)
    if cart is None:
        raise RuntimeError("active cart vanished after upsert")  # impossible in one transaction
    return cart


async def list_items(
    session: AsyncSession, cart_id: uuid.UUID
) -> list[Row[CartItem, Product, Merchant]]:
    """Every line with its product and merchant, oldest first."""
    result = await session.execute(
        select(CartItem, Product, Merchant)
        .join(Product, Product.id == CartItem.product_id)
        .join(Merchant, Merchant.id == CartItem.merchant_id)
        .where(CartItem.cart_id == cart_id)
        .order_by(CartItem.created_at, CartItem.id)
    )
    return list(result.all())


async def get_item(
    session: AsyncSession, cart_id: uuid.UUID, item_id: uuid.UUID
) -> CartItem | None:
    """The line only if it is in ``cart_id``."""
    return await session.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart_id)
    )


async def find_same_item(
    session: AsyncSession,
    cart_id: uuid.UUID,
    *,
    product_id: uuid.UUID,
    option_ids: Sequence[uuid.UUID],
    note: str | None,
) -> CartItem | None:
    """A line with the same product, options (sorted) and note."""
    return await session.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart_id,
            CartItem.product_id == product_id,
            CartItem.option_ids == list(option_ids),
            CartItem.note.is_not_distinct_from(note),
        )
    )


async def merchant_ids(session: AsyncSession, cart_id: uuid.UUID) -> set[uuid.UUID]:
    result = await session.scalars(
        select(CartItem.merchant_id).where(CartItem.cart_id == cart_id).distinct()
    )
    return set(result)


async def get_product_with_merchant(
    session: AsyncSession, product_id: uuid.UUID
) -> Row[Product, Merchant] | None:
    result = await session.execute(
        select(Product, Merchant)
        .join(Merchant, Merchant.id == Product.merchant_id)
        .where(Product.id == product_id)
    )
    return result.first()


async def open_now(
    session: AsyncSession, merchant_ids: Sequence[uuid.UUID], now: LocalNow
) -> dict[uuid.UUID, bool]:
    """Whether each merchant is open now (switch on and inside its hours)."""
    if not merchant_ids:
        return {}
    result = await session.execute(
        select(Merchant.id, is_open_now(now)).where(Merchant.id.in_(merchant_ids))
    )
    return {merchant_id: bool(is_open) for merchant_id, is_open in result.all()}


async def add_item(session: AsyncSession, item: CartItem) -> CartItem:
    session.add(item)
    await session.flush()
    return item


async def save(session: AsyncSession) -> None:
    await session.flush()


async def delete_item(session: AsyncSession, item: CartItem) -> None:
    await session.delete(item)
    await session.flush()


async def delete_all_items(session: AsyncSession, cart_id: uuid.UUID) -> None:
    await session.execute(
        delete(CartItem)
        .where(CartItem.cart_id == cart_id)
        .execution_options(synchronize_session=False)
    )
