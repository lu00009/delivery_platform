"""Checkout: quote the cart, then place it as one order per merchant (``pending_payment``).

**Quote** (``POST /checkout/quote``) prices the customer's cart for one of
their saved addresses, merchant by merchant:

- subtotal: the lines at current catalog prices;
- delivery fee: ``quote_delivery_fee`` on the road distance, taken as the
  straight-line (geodesic) distance merchant to address times
  ``ROAD_FACTOR``, rounded up to the metre;
- service fee: ``service_fee_santim`` of the settings in force, per order;
- discount: the promo code's discount on the checkout subtotal, split across
  the orders in proportion to their subtotals (the platform funds it);
- total: subtotal + delivery fee + service fee - discount.

It refuses, in this order: an empty cart (409 ``CART_EMPTY``), an unknown
address (404 ``ADDRESS_NOT_FOUND``), an address outside every active zone
(422 ``ADDRESS_NOT_SERVED``), a merchant that is closed or not approved
(409 ``MERCHANT_CLOSED``), any line problem the cart reports, price changes
included (409 ``CART_HAS_PROBLEMS``), a road distance over
``max_delivery_distance_km`` (422 ``DELIVERY_TOO_FAR``), a merchant subtotal
under ``min_order_santim`` (422 ``BELOW_MIN_ORDER``) and promo code errors.
The numbers are kept in Redis for ``QUOTE_TTL_SECONDS`` under a new
``quote_id``.

**Place** (``POST /checkout/place``) needs an ``Idempotency-Key``. In the
request's single transaction it locks the cart, the promo code and every
product in the cart (in that order, products by id, so concurrent checkouts
cannot deadlock), prices the cart again exactly as the quote did and refuses
with 409 ``QUOTE_CHANGED`` unless every number, line and the settings
version are the same. It then decrements tracked stock, creates the
checkout group and its orders with snapshots of the address and lines, and
marks the cart checked out. A missing, expired or foreign quote is 409
``QUOTE_EXPIRED``: the client quotes again.
"""

import math
import secrets
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.addresses import repository as addresses_repository
from app.modules.addresses.errors import AddressNotFound
from app.modules.addresses.models import Address
from app.modules.addresses.repository import point
from app.modules.browse.service import local_now
from app.modules.cart import repository as cart_repository
from app.modules.cart.models import Cart, CartItem, CartStatus
from app.modules.cart.schemas import CartProblemCode
from app.modules.cart.service import check_options, in_stock, is_public, unit_price
from app.modules.catalog import repository as catalog_repository
from app.modules.catalog import service as catalog_service
from app.modules.catalog.icons import IconKey, order_item_icon
from app.modules.catalog.models import Product, ProductOption, ProductOptionGroup
from app.modules.checkout import quote_store, repository
from app.modules.checkout.errors import (
    AddressNotServed,
    BelowMinimumOrder,
    CartEmpty,
    CartHasProblems,
    DeliveryTooFar,
    MerchantClosed,
    QuoteChanged,
    QuoteExpired,
)
from app.modules.checkout.quote_store import (
    QUOTE_TTL_SECONDS,
    QuotedGroup,
    QuotedLine,
    QuoteNumbers,
    StoredQuote,
)
from app.modules.checkout.schemas import (
    DeliveryAddressOut,
    OrderItemOptionOut,
    OrderItemOut,
    OrderOut,
    PlaceIn,
    PlaceOut,
    QuoteGroupOut,
    QuoteIn,
    QuoteOut,
)
from app.modules.idempotency import service as idempotency
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants.models import Merchant, MerchantStatus
from app.modules.orders import repository as orders_repository
from app.modules.orders import state_machine
from app.modules.orders.models import (
    CheckoutGroup,
    CheckoutGroupStatus,
    Order,
    OrderItem,
)
from app.modules.platform_settings.schemas import PlatformSettingsSnapshot
from app.modules.platform_settings.service import get_current_settings, quote_delivery_fee
from app.modules.promos import service as promos_service
from app.modules.promos.errors import PromoCodeInvalid
from app.modules.promos.models import PromoCode
from app.modules.users.models import User
from app.modules.zones.service import is_point_served

# Roads are longer than the straight line; fees and the distance limit use this estimate.
ROAD_FACTOR = 1.3
METERS_PER_KM = 1_000
BPS_DENOMINATOR = 10_000
IDEMPOTENCY_SCOPE = "checkout.place"

# Order short codes: "AD-" and 5 characters without look-alikes (0/O, 1/I/L, U/V).
SHORT_CODE_PREFIX = "AD-"
SHORT_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTWXYZ"
SHORT_CODE_LENGTH = 5
SHORT_CODE_ATTEMPTS = 5


# ---------------------------------------------------------------------------
# Pure helpers


def road_distance_m(straight_line_m: float) -> int:
    """The straight-line distance times ``ROAD_FACTOR``, rounded up to the metre."""
    return math.ceil(straight_line_m * ROAD_FACTOR)


def bps_of(amount_santim: int, bps: int) -> int:
    """``amount * bps / 10000``, rounded half up to the santim."""
    return (amount_santim * bps + BPS_DENOMINATOR // 2) // BPS_DENOMINATOR


def new_short_code() -> str:
    suffix = "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(SHORT_CODE_LENGTH))
    return SHORT_CODE_PREFIX + suffix


# ---------------------------------------------------------------------------
# Pricing


@dataclass(frozen=True)
class PricedLine:
    item: CartItem
    product: Product
    options: list[ProductOption]  # chosen, in the product's order
    group_names: dict[uuid.UUID, str]  # option group id -> name
    unit_price_santim: int

    @property
    def line_total_santim(self) -> int:
        return self.unit_price_santim * self.item.quantity


@dataclass(frozen=True)
class PricedGroup:
    merchant: Merchant
    lines: list[PricedLine]
    distance_m: int
    subtotal_santim: int
    delivery_fee_santim: int
    service_fee_santim: int
    discount_santim: int
    commission_santim: int
    courier_earning_santim: int

    @property
    def total_santim(self) -> int:
        return (
            self.subtotal_santim
            + self.delivery_fee_santim
            + self.service_fee_santim
            - self.discount_santim
        )


@dataclass(frozen=True)
class Pricing:
    address: Address
    promo: PromoCode | None
    settings: PlatformSettingsSnapshot
    groups: list[PricedGroup]

    def numbers(self) -> QuoteNumbers:
        return QuoteNumbers(
            address_id=self.address.id,
            promo_code_id=self.promo.id if self.promo else None,
            settings_version=self.settings.version,
            lines=[
                QuotedLine(
                    item_id=line.item.id,
                    product_id=line.product.id,
                    quantity=line.item.quantity,
                    option_ids=list(line.item.option_ids),
                    unit_price_santim=line.unit_price_santim,
                )
                for group in self.groups
                for line in group.lines
            ],
            groups=[
                QuotedGroup(
                    merchant_id=group.merchant.id,
                    distance_m=group.distance_m,
                    subtotal_santim=group.subtotal_santim,
                    delivery_fee_santim=group.delivery_fee_santim,
                    service_fee_santim=group.service_fee_santim,
                    discount_santim=group.discount_santim,
                    total_santim=group.total_santim,
                )
                for group in self.groups
            ],
        )


async def _non_empty(session: AsyncSession, cart: Cart | None) -> Cart:
    if cart is None or not await cart_repository.merchant_ids(session, cart.id):
        raise CartEmpty()
    return cart


async def _get_address(session: AsyncSession, customer: User, address_id: uuid.UUID) -> Address:
    address = await addresses_repository.get_for_user(session, customer.id, address_id)
    if address is None:
        raise AddressNotFound()
    if not await is_point_served(session, address.latitude, address.longitude):
        raise AddressNotServed()
    return address


async def _price_lines(
    session: AsyncSession, env: Settings, cart: Cart, now: datetime
) -> tuple[list[Merchant], dict[uuid.UUID, list[PricedLine]]]:
    """The cart's lines priced now, by merchant; raises on any problem."""
    rows = await repository.cart_lines(session, cart.id)
    if not rows:
        raise CartEmpty()

    merchants = list({merchant.id: merchant for _, _, merchant in rows}.values())
    open_now = await cart_repository.open_now(session, [m.id for m in merchants], local_now(now))
    # A merchant whose category an admin switched off takes no orders.
    disabled = await merchants_repository.disabled_categories(session)
    closed = [
        m.id
        for m in merchants
        if m.status != MerchantStatus.APPROVED
        or m.category in disabled
        or m.location is None
        or not open_now[m.id]
    ]
    if closed:
        raise MerchantClosed(details={"merchant_ids": [str(i) for i in closed]})

    product_ids = list({product.id for _, product, _ in rows})
    groups = await catalog_repository.list_option_groups(session, product_ids)
    options = await catalog_repository.list_options(session, [g.id for g in groups])
    groups_by_product: dict[uuid.UUID, list[ProductOptionGroup]] = defaultdict(list)
    for group in groups:
        groups_by_product[group.product_id].append(group)
    options_by_group: dict[uuid.UUID, list[ProductOption]] = defaultdict(list)
    for option in options:
        options_by_group[option.group_id].append(option)
    group_names = {g.id: g.name for g in groups}

    # Stock is checked against every line of the product together.
    quantity_by_product: dict[uuid.UUID, int] = defaultdict(int)
    for item, product, _ in rows:
        quantity_by_product[product.id] += item.quantity

    problems: list[dict[str, object]] = []
    lines: dict[uuid.UUID, list[PricedLine]] = defaultdict(list)
    for item, product, merchant in rows:
        product_groups = groups_by_product[product.id]
        product_options = [o for g in product_groups for o in options_by_group[g.id]]
        check = check_options(product_groups, product_options, item.option_ids)
        price = unit_price(product, check.selected)
        codes: list[CartProblemCode] = []
        problem: dict[str, object] = {"item_id": str(item.id), "product_id": str(product.id)}
        if not (is_public(product, merchant, env, disabled) and product.is_available):
            codes.append(CartProblemCode.PRODUCT_UNAVAILABLE)
        elif not in_stock(product, quantity_by_product[product.id]):
            codes.append(CartProblemCode.OUT_OF_STOCK)
            problem["available_qty"] = product.stock_qty
        if not check.ok:
            codes.append(CartProblemCode.OPTION_INVALID)
        elif price != item.unit_price_snapshot_santim:
            codes.append(CartProblemCode.PRICE_CHANGED)
        if codes:
            problems.append({**problem, "problems": [c.value for c in codes]})
        lines[merchant.id].append(
            PricedLine(
                item=item,
                product=product,
                options=check.selected,
                group_names=group_names,
                unit_price_santim=price,
            )
        )
    if problems:
        raise CartHasProblems(details={"items": problems})
    return merchants, lines


async def _price(
    session: AsyncSession,
    env: Settings,
    settings: PlatformSettingsSnapshot,
    customer: User,
    cart: Cart,
    address: Address,
    promo: PromoCode | None,
    now: datetime,
) -> Pricing:
    merchants, lines = await _price_lines(session, env, cart, now)

    straight = await repository.straight_line_distances_m(
        session, [m.id for m in merchants], address.id
    )
    max_distance_m = int(settings.max_delivery_distance_km * METERS_PER_KM)
    distances: dict[uuid.UUID, int] = {}
    for merchant in merchants:
        meters = straight[merchant.id]
        if meters is None:  # approved merchants always have a location
            raise MerchantClosed(details={"merchant_ids": [str(merchant.id)]})
        distances[merchant.id] = road_distance_m(meters)
        if distances[merchant.id] > max_distance_m:
            raise DeliveryTooFar(
                details={
                    "merchant_id": str(merchant.id),
                    "distance_m": distances[merchant.id],
                    "max_distance_m": max_distance_m,
                }
            )

    subtotals = [sum(line.line_total_santim for line in lines[m.id]) for m in merchants]
    for merchant, subtotal in zip(merchants, subtotals, strict=True):
        if subtotal < settings.min_order_santim:
            raise BelowMinimumOrder(
                details={
                    "merchant_id": str(merchant.id),
                    "subtotal_santim": subtotal,
                    "min_order_santim": settings.min_order_santim,
                }
            )

    discounts = [0] * len(merchants)
    if promo is not None:
        await promos_service.check_redeemable(
            session, promo, customer_id=customer.id, subtotal_santim=sum(subtotals), now=now
        )
        total_discount = promos_service.discount_for(promo, sum(subtotals))
        discounts = promos_service.split_proportionally(total_discount, subtotals)

    groups = []
    for merchant, subtotal, discount in zip(merchants, subtotals, discounts, strict=True):
        delivery_fee = quote_delivery_fee(distances[merchant.id], settings)
        commission_bps = (
            merchant.commission_rate_bps
            if merchant.commission_rate_bps is not None
            else settings.commission_rate_bps
        )
        groups.append(
            PricedGroup(
                merchant=merchant,
                lines=lines[merchant.id],
                distance_m=distances[merchant.id],
                subtotal_santim=subtotal,
                delivery_fee_santim=delivery_fee,
                service_fee_santim=settings.service_fee_santim,
                discount_santim=discount,
                # The platform funds the discount: commission is on the full subtotal.
                commission_santim=bps_of(subtotal, commission_bps),
                courier_earning_santim=bps_of(delivery_fee, settings.courier_share_bps),
            )
        )
    return Pricing(address=address, promo=promo, settings=settings, groups=groups)


# ---------------------------------------------------------------------------
# Quote


def _quote_out(quote: StoredQuote, pricing: Pricing) -> QuoteOut:
    groups = [
        QuoteGroupOut(
            merchant_id=g.merchant.id,
            merchant_name=g.merchant.name,
            distance_m=g.distance_m,
            subtotal_santim=g.subtotal_santim,
            delivery_fee_santim=g.delivery_fee_santim,
            service_fee_santim=g.service_fee_santim,
            discount_santim=g.discount_santim,
            total_santim=g.total_santim,
        )
        for g in pricing.groups
    ]
    return QuoteOut(
        quote_id=quote.quote_id,
        expires_at=quote.expires_at,
        address_id=pricing.address.id,
        promo_code=pricing.promo.code if pricing.promo else None,
        settings_version=pricing.settings.version,
        groups=groups,
        subtotal_santim=sum(g.subtotal_santim for g in groups),
        delivery_fee_santim=sum(g.delivery_fee_santim for g in groups),
        service_fee_santim=sum(g.service_fee_santim for g in groups),
        discount_santim=sum(g.discount_santim for g in groups),
        total_santim=sum(g.total_santim for g in groups),
    )


async def quote(
    session: AsyncSession,
    redis: Redis,
    env: Settings,
    customer: User,
    now: datetime,
    data: QuoteIn,
) -> QuoteOut:
    cart = await _non_empty(session, await cart_repository.get_active_cart(session, customer.id))
    address = await _get_address(session, customer, data.address_id)
    settings = await get_current_settings(session, redis)
    promo: PromoCode | None = None
    if data.promo_code is not None:
        promo = await promos_service.find_by_code(session, data.promo_code)
        if promo is None:
            raise PromoCodeInvalid(details={"reason": "not_found"})
    pricing = await _price(session, env, settings, customer, cart, address, promo, now)
    stored = StoredQuote(
        quote_id=uuid.uuid4(),
        customer_id=customer.id,
        expires_at=now + timedelta(seconds=QUOTE_TTL_SECONDS),
        numbers=pricing.numbers(),
    )
    await quote_store.save(redis, stored)
    return _quote_out(stored, pricing)


# ---------------------------------------------------------------------------
# Place


def _order_out(
    order: Order, merchant: Merchant, items: list[OrderItem], address: Address
) -> OrderOut:
    return OrderOut(
        id=order.id,
        short_code=order.short_code,
        merchant_id=merchant.id,
        merchant_name=merchant.name,
        status=order.status,
        delivery_address=DeliveryAddressOut(
            latitude=address.latitude,
            longitude=address.longitude,
            address_text=order.delivery_address_text,
            landmark=order.delivery_landmark,
            instructions=order.delivery_instructions,
            contact_phone=order.contact_phone,
        ),
        distance_m=order.delivery_distance_m,
        subtotal_santim=order.subtotal_santim,
        delivery_fee_santim=order.delivery_fee_santim,
        service_fee_santim=order.service_fee_santim,
        discount_santim=order.discount_santim,
        total_santim=order.total_santim,
        items=[
            OrderItemOut(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name,
                icon_key=order_item_icon(item.icon_key, item.product_name),
                options=[OrderItemOptionOut.model_validate(o) for o in item.options],
                unit_price_santim=item.unit_price_santim,
                quantity=item.quantity,
                line_total_santim=item.line_total_santim,
                note=item.note,
            )
            for item in items
        ],
        created_at=order.created_at,
    )


def _order_items(
    order: Order, group: PricedGroup, icons: dict[uuid.UUID, IconKey]
) -> list[OrderItem]:
    return [
        OrderItem(
            order_id=order.id,
            product_id=line.product.id,
            product_name=line.product.name,
            icon_key=icons[line.product.id],
            unit_price_santim=line.unit_price_santim,
            options=[
                {
                    "option_id": str(option.id),
                    "group_name": line.group_names[option.group_id],
                    "name": option.name,
                    "price_delta_santim": option.price_delta_santim,
                }
                for option in line.options
            ],
            quantity=line.item.quantity,
            line_total_santim=line.line_total_santim,
            note=line.item.note,
        )
        for line in group.lines
    ]


async def _insert_order(session: AsyncSession, order: Order) -> Order:
    for _ in range(SHORT_CODE_ATTEMPTS):
        order.short_code = new_short_code()
        try:
            return await orders_repository.add_order(session, order)
        except orders_repository.ShortCodeTaken:
            continue
    raise RuntimeError("could not find a free order short code")


async def _create_orders(
    session: AsyncSession, customer: User, pricing: Pricing, payment_data: PlaceIn
) -> PlaceOut:
    group_row = await orders_repository.add_checkout_group(
        session,
        CheckoutGroup(
            customer_id=customer.id,
            status=CheckoutGroupStatus.PENDING_PAYMENT,
            payment_method=payment_data.payment_method,
            total_santim=sum(g.total_santim for g in pricing.groups),
            promo_code_id=pricing.promo.id if pricing.promo else None,
            discount_santim=sum(g.discount_santim for g in pricing.groups),
        ),
    )
    address = pricing.address
    if customer.phone is None:  # the router requires a verified phone
        raise RuntimeError("checkout customer has no phone")
    product_icons = await catalog_service.load_product_icons(
        session, [line.product for group in pricing.groups for line in group.lines]
    )
    icons = {product_id: icon.icon_key for product_id, icon in product_icons.items()}
    orders_out = []
    for group in pricing.groups:
        order = await _insert_order(
            session,
            Order(
                checkout_group_id=group_row.id,
                customer_id=customer.id,
                merchant_id=group.merchant.id,
                # status: pending_payment, the model's default.
                delivery_location=point(address.latitude, address.longitude),
                delivery_address_text=address.address_text,
                delivery_landmark=address.landmark,
                delivery_instructions=address.instructions,
                contact_phone=customer.phone,
                delivery_distance_m=group.distance_m,
                subtotal_santim=group.subtotal_santim,
                delivery_fee_santim=group.delivery_fee_santim,
                service_fee_santim=group.service_fee_santim,
                discount_santim=group.discount_santim,
                total_santim=group.total_santim,
                commission_santim=group.commission_santim,
                courier_earning_santim=group.courier_earning_santim,
                settings_version=pricing.settings.version,
                merchant_prep_min=group.merchant.prep_time_default_min,
            ),
        )
        await state_machine.record_created(session, order, state_machine.Actor.from_user(customer))
        items = _order_items(order, group, icons)
        await orders_repository.add_items(session, items)
        orders_out.append(_order_out(order, group.merchant, items, address))
    return PlaceOut(
        checkout_group_id=group_row.id,
        status=group_row.status,
        payment_method=group_row.payment_method,
        promo_code=pricing.promo.code if pricing.promo else None,
        discount_santim=group_row.discount_santim,
        total_santim=group_row.total_santim,
        orders=orders_out,
        created_at=group_row.created_at,
    )


def _decrement_stock(pricing: Pricing) -> None:
    """Take the ordered quantities off tracked stock (the products are locked)."""
    products: dict[uuid.UUID, Product] = {}
    quantities: dict[uuid.UUID, int] = defaultdict(int)
    for group in pricing.groups:
        for line in group.lines:
            products[line.product.id] = line.product
            quantities[line.product.id] += line.item.quantity
    for product_id, quantity in quantities.items():
        product = products[product_id]
        if product.stock_qty is not None:
            product.stock_qty -= quantity


async def place(
    session: AsyncSession,
    redis: Redis,
    env: Settings,
    customer: User,
    now: datetime,
    idempotency_key: str,
    data: PlaceIn,
) -> PlaceOut:
    claim = await idempotency.begin(
        session,
        user_id=customer.id,
        scope=IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        now=now,
    )
    if claim.replay is not None:
        return PlaceOut.model_validate(claim.replay)

    stored = await quote_store.load(redis, data.quote_id)
    if stored is None or stored.customer_id != customer.id or stored.expires_at <= now:
        raise QuoteExpired()
    quoted = stored.numbers

    # Lock order: cart, promo code, products (by id). Every checkout takes them so.
    cart = await _non_empty(session, await cart_repository.lock_active_cart(session, customer.id))
    address = await _get_address(session, customer, quoted.address_id)
    settings = await get_current_settings(session, redis)
    if settings.version != quoted.settings_version:
        raise QuoteChanged()
    promo: PromoCode | None = None
    if quoted.promo_code_id is not None:
        promo = await promos_service.lock(session, quoted.promo_code_id)
        if promo is None:  # deleted since the quote
            raise QuoteChanged()
    await repository.lock_cart_products(session, cart.id)

    pricing = await _price(session, env, settings, customer, cart, address, promo, now)
    if pricing.numbers() != quoted:
        raise QuoteChanged()

    _decrement_stock(pricing)
    out = await _create_orders(session, customer, pricing, data)
    cart.status = CartStatus.CHECKED_OUT
    await cart_repository.save(session)
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out
