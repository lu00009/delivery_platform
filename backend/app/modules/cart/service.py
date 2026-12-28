"""The signed-in customer's cart, with items from up to ``MAX_MERCHANTS_PER_CART`` merchants.

Prices always come from the catalog: a line stores the unit price (product
price plus option deltas) the server computed when it was added or last
changed, and ``GET /cart`` compares it with the current price to report
``PRICE_CHANGED``. Requests never carry prices.

Adding a line validates it fully: the product must be public (approved
merchant, active, not hidden as prescription-only), available and in stock,
and the options must exist, be available and meet every group's min/max.
A merchant that is closed right now is allowed, so customers can fill the
cart ahead of opening; ``GET /cart`` reports ``MERCHANT_CLOSED``. Adding
the same product with the same options and note increases that line's
quantity instead of adding a second line.

``PATCH`` validates the line as a whole again with its new values and saves
the current price, which is how a customer accepts a price change. A line
that can no longer be ordered can only be deleted.

Every write locks the user's active cart (``SELECT ... FOR UPDATE``), so two
devices adding at the same time cannot exceed the merchant limit or create
two lines for the same choices. Another user's line gets the same 404
``CART_ITEM_NOT_FOUND`` as an unknown id.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import Storage
from app.modules.browse.service import local_now
from app.modules.cart import repository
from app.modules.cart.errors import (
    CartItemNotFound,
    CartMerchantLimitReached,
    OptionInvalid,
    OptionSelectionInvalid,
    OutOfStock,
    ProductUnavailable,
    QuantityLimitExceeded,
)
from app.modules.cart.models import MAX_ITEM_QUANTITY, Cart, CartItem
from app.modules.cart.schemas import (
    CartItemAddIn,
    CartItemOut,
    CartItemProblemOut,
    CartItemUpdateIn,
    CartMerchantOut,
    CartOptionOut,
    CartOut,
    CartProblemCode,
)
from app.modules.catalog import repository as catalog_repository
from app.modules.catalog import service as catalog_service
from app.modules.catalog.errors import ProductNotFound
from app.modules.catalog.models import Product, ProductOption, ProductOptionGroup
from app.modules.idempotency import service as idempotency
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants.models import Merchant, MerchantCategory, MerchantStatus
from app.modules.uploads.thumbnails import thumbnail_url
from app.modules.users.models import User

# Each merchant in a cart becomes a separate pickup; more would make dispatch unmanageable.
MAX_MERCHANTS_PER_CART = 3
# Idempotency-Key scope of POST /cart/items.
ADD_ITEM_IDEMPOTENCY_SCOPE = "cart.add_item"

# Lines with these problems cannot be ordered and are left out of subtotals.
BLOCKING_PROBLEMS = frozenset(
    {
        CartProblemCode.PRODUCT_UNAVAILABLE,
        CartProblemCode.OUT_OF_STOCK,
        CartProblemCode.OPTION_INVALID,
    }
)


# ---------------------------------------------------------------------------
# Pricing and validation (pure)


@dataclass(frozen=True)
class OptionCheck:
    """The result of checking chosen option ids against a product's option groups."""

    selected: list[ProductOption]  # chosen, existing and available, in the product's order
    invalid_option_ids: list[uuid.UUID]  # unknown, of another product, or unavailable
    invalid_groups: list[tuple[ProductOptionGroup, int]]  # (group, number chosen) outside min..max

    @property
    def ok(self) -> bool:
        return not self.invalid_option_ids and not self.invalid_groups


def check_options(
    groups: Sequence[ProductOptionGroup],
    options: Sequence[ProductOption],
    option_ids: Sequence[uuid.UUID],
) -> OptionCheck:
    """Check ``option_ids`` against the product's ``groups`` and all their ``options``."""
    chosen = set(option_ids)
    selected = [o for o in options if o.id in chosen and o.is_available]
    selected_ids = {o.id for o in selected}
    count_by_group: dict[uuid.UUID, int] = defaultdict(int)
    for option in selected:
        count_by_group[option.group_id] += 1
    return OptionCheck(
        selected=selected,
        invalid_option_ids=sorted(chosen - selected_ids),
        invalid_groups=[
            (group, count_by_group[group.id])
            for group in groups
            if not group.min_select <= count_by_group[group.id] <= group.max_select
        ],
    )


def unit_price(product: Product, selected: Sequence[ProductOption]) -> int:
    """Product price plus the chosen options' deltas, santim."""
    return product.price_santim + sum(o.price_delta_santim for o in selected)


def is_public(
    product: Product,
    merchant: Merchant,
    settings: Settings,
    disabled: frozenset[MerchantCategory],
) -> bool:
    """The same rule as public browsing, apart from availability and stock.

    ``disabled``: the merchant categories an admin switched off
    (``merchants_repository.disabled_categories``).
    """
    return (
        merchant.status == MerchantStatus.APPROVED
        and merchant.category not in disabled
        and product.is_active
        and (settings.public_prescription_products_enabled or not product.requires_prescription)
    )


def in_stock(product: Product, quantity: int) -> bool:
    return product.stock_qty is None or product.stock_qty >= quantity


# ---------------------------------------------------------------------------
# Output


def _empty_cart() -> CartOut:
    return CartOut(
        merchants=[],
        max_merchants=MAX_MERCHANTS_PER_CART,
        item_count=0,
        subtotal_santim=0,
        has_problems=False,
    )


def _open(
    merchant: Merchant, open_now: dict[uuid.UUID, bool], disabled: frozenset[MerchantCategory]
) -> bool:
    """Taking orders now: approved, its category on, and open by its hours."""
    return (
        merchant.status == MerchantStatus.APPROVED
        and merchant.category not in disabled
        and open_now[merchant.id]
    )


def _problems(
    item: CartItem,
    product: Product,
    merchant_open: bool,
    check: OptionCheck,
    current_price: int,
    settings: Settings,
    merchant: Merchant,
    disabled: frozenset[MerchantCategory],
) -> list[CartItemProblemOut]:
    problems: list[CartItemProblemOut] = []
    if not merchant_open:
        problems.append(CartItemProblemOut(code=CartProblemCode.MERCHANT_CLOSED))
    if not (is_public(product, merchant, settings, disabled) and product.is_available):
        problems.append(CartItemProblemOut(code=CartProblemCode.PRODUCT_UNAVAILABLE))
    elif not in_stock(product, item.quantity):
        problems.append(
            CartItemProblemOut(code=CartProblemCode.OUT_OF_STOCK, available_qty=product.stock_qty)
        )
    if not check.ok:
        problems.append(
            CartItemProblemOut(
                code=CartProblemCode.OPTION_INVALID,
                option_ids=check.invalid_option_ids,
                group_ids=[group.id for group, _ in check.invalid_groups],
            )
        )
    elif current_price != item.unit_price_snapshot_santim:
        # Only meaningful when the options are valid; otherwise the line must be fixed first.
        problems.append(
            CartItemProblemOut(
                code=CartProblemCode.PRICE_CHANGED,
                old_unit_price_santim=item.unit_price_snapshot_santim,
                new_unit_price_santim=current_price,
            )
        )
    return problems


async def _cart_out(
    session: AsyncSession, storage: Storage, settings: Settings, cart: Cart, now: datetime
) -> CartOut:
    rows = await repository.list_items(session, cart.id)
    if not rows:
        return _empty_cart()
    disabled = await merchants_repository.disabled_categories(session)

    product_ids = list({product.id for _, product, _ in rows})
    groups = await catalog_repository.list_option_groups(session, product_ids)
    options = await catalog_repository.list_options(session, [g.id for g in groups])
    groups_by_product: dict[uuid.UUID, list[ProductOptionGroup]] = defaultdict(list)
    for group in groups:
        groups_by_product[group.product_id].append(group)
    options_by_group: dict[uuid.UUID, list[ProductOption]] = defaultdict(list)
    for option in options:
        options_by_group[option.group_id].append(option)

    icons = await catalog_service.load_product_icons(session, [product for _, product, _ in rows])

    merchants_in_order = list({m.id: m for _, _, m in rows}.values())
    open_now = await repository.open_now(
        session, [m.id for m in merchants_in_order], local_now(now)
    )

    items_by_merchant: dict[uuid.UUID, list[CartItemOut]] = defaultdict(list)
    subtotals: dict[uuid.UUID, int] = defaultdict(int)
    for item, product, merchant in rows:
        product_groups = groups_by_product[product.id]
        product_options = [o for g in product_groups for o in options_by_group[g.id]]
        check = check_options(product_groups, product_options, item.option_ids)
        price = unit_price(product, check.selected)
        merchant_open = _open(merchant, open_now, disabled)
        problems = _problems(
            item, product, merchant_open, check, price, settings, merchant, disabled
        )
        line_total = price * item.quantity
        if not any(p.code in BLOCKING_PROBLEMS for p in problems):
            subtotals[merchant.id] += line_total
        items_by_merchant[merchant.id].append(
            CartItemOut(
                id=item.id,
                product_id=product.id,
                product_name=product.name,
                image_url=catalog_service.first_thumbnail_url(storage, product.image_keys),
                icon_key=icons[product.id].icon_key,
                quantity=item.quantity,
                note=item.note,
                options=[
                    CartOptionOut(
                        id=o.id,
                        group_id=o.group_id,
                        name=o.name,
                        price_delta_santim=o.price_delta_santim,
                    )
                    for o in check.selected
                ],
                unit_price_santim=price,
                unit_price_snapshot_santim=item.unit_price_snapshot_santim,
                line_total_santim=line_total,
                problems=problems,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
        )

    merchants = [
        CartMerchantOut(
            merchant_id=m.id,
            name=m.name,
            slug=m.slug,
            logo_url=thumbnail_url(storage, m.logo_key),
            is_open_now=_open(m, open_now, disabled),
            subtotal_santim=subtotals[m.id],
            items=items_by_merchant[m.id],
        )
        for m in merchants_in_order
    ]
    return CartOut(
        merchants=merchants,
        max_merchants=MAX_MERCHANTS_PER_CART,
        item_count=sum(item.quantity for item, _, _ in rows),
        subtotal_santim=sum(subtotals.values()),
        has_problems=any(i.problems for m in merchants for i in m.items),
    )


# ---------------------------------------------------------------------------
# Validation on writes


async def _validated_price(
    session: AsyncSession, product: Product, option_ids: Sequence[uuid.UUID], quantity: int
) -> int:
    """The unit price for these choices; raises if the options or stock do not allow them."""
    groups = await catalog_repository.list_option_groups(session, [product.id])
    options = await catalog_repository.list_options(session, [g.id for g in groups])
    check = check_options(groups, options, option_ids)
    if check.invalid_option_ids:
        raise OptionInvalid(details={"option_ids": [str(i) for i in check.invalid_option_ids]})
    if check.invalid_groups:
        raise OptionSelectionInvalid(
            details={
                "groups": [
                    {
                        "group_id": str(group.id),
                        "name": group.name,
                        "min_select": group.min_select,
                        "max_select": group.max_select,
                        "selected": selected,
                    }
                    for group, selected in check.invalid_groups
                ]
            }
        )
    if not in_stock(product, quantity):
        raise OutOfStock(details={"available_qty": product.stock_qty})
    return unit_price(product, check.selected)


# ---------------------------------------------------------------------------
# Endpoints


async def get_cart(
    session: AsyncSession, storage: Storage, settings: Settings, user: User, now: datetime
) -> CartOut:
    cart = await repository.get_active_cart(session, user.id)
    if cart is None:
        return _empty_cart()
    return await _cart_out(session, storage, settings, cart, now)


async def add_item(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    user: User,
    now: datetime,
    data: CartItemAddIn,
    *,
    idempotency_key: str | None = None,
) -> CartOut:
    if idempotency_key is None:
        return await _add_item(session, storage, settings, user, now, data)
    claim = await idempotency.begin(
        session,
        user_id=user.id,
        scope=ADD_ITEM_IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        now=now,
    )
    if claim.replay is not None:
        return CartOut.model_validate(claim.replay)
    out = await _add_item(session, storage, settings, user, now, data)
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out


async def _add_item(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    user: User,
    now: datetime,
    data: CartItemAddIn,
) -> CartOut:
    cart = await repository.lock_or_create_active_cart(session, user.id)

    row = await repository.get_product_with_merchant(session, data.product_id)
    disabled = await merchants_repository.disabled_categories(session)
    # A product customers cannot see is a 404, as in browsing.
    if row is None or not is_public(row[0], row[1], settings, disabled):
        raise ProductNotFound()
    product, merchant = row
    if not product.is_available:
        raise ProductUnavailable()

    option_ids = sorted(data.option_ids)
    existing = await repository.find_same_item(
        session, cart.id, product_id=product.id, option_ids=option_ids, note=data.note
    )
    quantity = data.quantity + (existing.quantity if existing else 0)
    if quantity > MAX_ITEM_QUANTITY:
        raise QuantityLimitExceeded(
            details={
                "max": MAX_ITEM_QUANTITY,
                "in_cart": existing.quantity if existing else 0,
            }
        )
    if existing is None:
        merchant_ids = await repository.merchant_ids(session, cart.id)
        if merchant.id not in merchant_ids and len(merchant_ids) >= MAX_MERCHANTS_PER_CART:
            raise CartMerchantLimitReached(details={"max": MAX_MERCHANTS_PER_CART})

    price = await _validated_price(session, product, option_ids, quantity)
    if existing is not None:
        existing.quantity = quantity
        existing.unit_price_snapshot_santim = price
        await repository.save(session)
    else:
        await repository.add_item(
            session,
            CartItem(
                cart_id=cart.id,
                merchant_id=merchant.id,
                product_id=product.id,
                quantity=quantity,
                option_ids=option_ids,
                note=data.note,
                unit_price_snapshot_santim=price,
            ),
        )
    return await _cart_out(session, storage, settings, cart, now)


async def _lock_cart_and_item(
    session: AsyncSession, user: User, item_id: uuid.UUID
) -> tuple[Cart, CartItem]:
    cart = await repository.lock_active_cart(session, user.id)
    item = await repository.get_item(session, cart.id, item_id) if cart else None
    if cart is None or item is None:
        raise CartItemNotFound()
    return cart, item


async def update_item(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    user: User,
    now: datetime,
    item_id: uuid.UUID,
    data: CartItemUpdateIn,
) -> CartOut:
    cart, item = await _lock_cart_and_item(session, user, item_id)
    row = await repository.get_product_with_merchant(session, item.product_id)
    disabled = await merchants_repository.disabled_categories(session)
    if row is None or not (is_public(row[0], row[1], settings, disabled) and row[0].is_available):
        raise ProductUnavailable()
    product = row[0]

    sent = data.model_fields_set
    quantity = data.quantity if data.quantity is not None else item.quantity
    option_ids = sorted(data.option_ids) if data.option_ids is not None else item.option_ids
    note = data.note if "note" in sent else item.note

    item.unit_price_snapshot_santim = await _validated_price(session, product, option_ids, quantity)
    item.quantity = quantity
    item.option_ids = option_ids
    item.note = note
    await repository.save(session)
    return await _cart_out(session, storage, settings, cart, now)


async def delete_item(session: AsyncSession, user: User, item_id: uuid.UUID) -> None:
    _, item = await _lock_cart_and_item(session, user, item_id)
    await repository.delete_item(session, item)


async def clear_cart(session: AsyncSession, user: User) -> None:
    """Remove every line. Clearing an empty or missing cart is not an error."""
    cart = await repository.lock_active_cart(session, user.id)
    if cart is not None:
        await repository.delete_all_items(session, cart.id)
