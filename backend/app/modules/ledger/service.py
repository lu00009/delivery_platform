"""The ledger: who is owed what, as append-only, balanced entries.

Each business event posts entries under one ``event_key`` that sum to zero
(``LedgerEntry`` explains the sign convention). Writing an event that already
exists is a no-op, so retries never count money twice. The events:

**Capture** (``capture:<order id>``, from ``payments.service`` when a payment
succeeds, for every order of the group, including one cancelled before the
money arrived): ``payment_gateway`` -total, ``customer`` +total. The
customer's balance is money paid for orders neither delivered nor refunded.

**Delivery** (``delivery:<order id>``, from ``state_machine.transition`` in
the transaction that moves the order to ``delivered``)::

    customer  order_payment  -total
    merchant  order_payment  +subtotal
    merchant  commission     -commission
    platform  commission     +commission
    courier   courier_fee    +courier_earning
    platform  courier_fee    -courier_earning
    platform  order_payment  +(delivery_fee + service_fee - discount)

so the merchant nets ``subtotal - commission``, the courier
``courier_earning`` and the platform ``commission + delivery_fee -
courier_earning + service_fee - discount`` (the platform funds discounts).

**Refund** (``refund:<refund id>``, from ``payments.service.request_refund``
when it is requested: the money is owed from then on, even if the provider
later fails the refund and an admin sends it by hand):

- order not delivered: ``customer`` -amount, ``payment_gateway`` +amount;
- delivered, full total: the delivery is reversed (merchant, courier and
  platform each give back what they got, as ``refund`` entries) and
  ``payment_gateway`` +total;
- delivered, part of the total: the platform funds it (``adjustment``:
  platform -amount, customer +amount) and it goes back to the customer
  (``refund``: customer -amount, payment_gateway +amount).

**Settlement** (``settlement:<order id>``, from ``orders.service`` when an
admin cancels or fails an order with less than a full refund): whatever the
customer still holds for the order (paid, not refunded) leaves the customer
account, so every final order leaves the customer a zero balance for it:

- ``retain_platform``: platform ``adjustment`` +held;
- ``compensate_merchant``: merchant +subtotal -commission (platform
  +commission), the courier +courier_earning if the order was picked up
  (platform -courier_earning), platform ``adjustment`` +(held - subtotal):
  the platform keeps the rest or funds the shortfall.

**Parcel settlement** (``parcel_settlement:<parcel id>``, from
``parcels.flow.admin_fail`` when an admin fails a paid parcel with less than a
full refund): whatever the sender still holds for the parcel leaves their
account:

- ``retain_platform``: platform ``adjustment`` +held;
- ``compensate_courier``: the courier ``courier_fee`` +courier_earning,
  platform ``adjustment`` +(held - courier_earning): the platform keeps the
  rest or funds the shortfall.

**Parcel goodwill refund** (``parcel_goodwill:<refund id>``, from
``parcels.flow.admin_refund``): the platform funds the refund (``adjustment``:
platform -amount, sender +amount), so the refund's own entry (sender -amount)
leaves what the sender holds for the parcel, and the courier's earning,
unchanged.

**Courier bonus** (``courier_bonus:<bonus id>``, from ``payouts.service``
when an admin gives a courier a bonus): platform ``adjustment`` -amount,
courier ``adjustment`` +amount. All of it is the courier's; it is paid out
with their next payout.

**Payout reservation** (``payout_reserve:<payout id>``, from ``payouts`` when a
payout is requested): the party ``payout_reserve`` -amount,
``payouts_pending`` +amount. The money has left the party's balance, so it
cannot be requested twice. ``payout_release:<payout id>`` is the reverse, when
the payout fails or is cancelled.

**Payout** (``payout:<payout id>``, from ``payouts`` when the payout is paid):
the reservation is reversed (``payout_reserve``) and replaced by the payout
(``payout``): the party -amount, ``payment_gateway`` +(amount - fee). The
withdrawal fee, if any, is the platform's (``adjustment`` +fee).
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.browse.service import LOCAL_TIMEZONE
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.ledger import repository
from app.modules.ledger.errors import InvalidDateRange
from app.modules.ledger.models import (
    GATEWAY_ACCOUNT,
    PAYOUTS_PENDING_ACCOUNT,
    PLATFORM_ACCOUNT,
    LedgerEntry,
    LedgerEntryType,
)
from app.modules.ledger.schemas import (
    CourierEarningsOut,
    CourierParcelEarningOut,
    CustomerBalanceOut,
    EarningsDayOut,
    EarningsOut,
    EarningsTotalsOut,
    MerchantEarningsOut,
    ParcelEarningKind,
)
from app.modules.merchants import service as merchants_service
from app.modules.orders.models import Order, OrderStatus, SettlementChoice
from app.modules.parcels import repository as parcels_repository
from app.modules.parcels.models import ParcelOrder, ParcelSettlementChoice, ParcelStatus
from app.modules.payouts import repository as payouts_repository
from app.modules.payouts.models import PayoutPartyType
from app.modules.users.models import User

T = LedgerEntryType


def merchant_account(merchant_id: uuid.UUID) -> str:
    return f"merchant:{merchant_id}"


def courier_account(courier_id: uuid.UUID) -> str:
    return f"courier:{courier_id}"


CUSTOMER_ACCOUNT_PREFIX = "customer:"


def customer_account(user_id: uuid.UUID) -> str:
    return f"{CUSTOMER_ACCOUNT_PREFIX}{user_id}"


def capture_key(order_id: uuid.UUID) -> str:
    return f"capture:{order_id}"


def delivery_key(order_id: uuid.UUID) -> str:
    return f"delivery:{order_id}"


def refund_key(refund_id: uuid.UUID) -> str:
    return f"refund:{refund_id}"


def settlement_key(order_id: uuid.UUID) -> str:
    return f"settlement:{order_id}"


def courier_bonus_key(bonus_id: uuid.UUID) -> str:
    return f"courier_bonus:{bonus_id}"


def parcel_capture_key(parcel_id: uuid.UUID) -> str:
    return f"parcel_capture:{parcel_id}"


def parcel_delivery_key(parcel_id: uuid.UUID) -> str:
    """Delivered or returned: the courier earns, the platform keeps the commission."""
    return f"parcel_delivery:{parcel_id}"


def parcel_fee_key(parcel_id: uuid.UUID) -> str:
    """A late cancel or a refusal at pickup: the cancellation fee goes to the courier."""
    return f"parcel_fee:{parcel_id}"


def parcel_failed_key(parcel_id: uuid.UUID) -> str:
    """An admin failed a picked-up parcel: the platform still pays the courier."""
    return f"parcel_failed:{parcel_id}"


def parcel_settlement_key(parcel_id: uuid.UUID) -> str:
    """An admin failed a paid parcel without a full refund and settled the rest."""
    return f"parcel_settlement:{parcel_id}"


def parcel_goodwill_key(refund_id: uuid.UUID) -> str:
    """An admin's goodwill refund of a parcel, funded by the platform."""
    return f"parcel_goodwill:{refund_id}"


def payout_key(payout_id: uuid.UUID) -> str:
    return f"payout:{payout_id}"


def payout_reserve_key(payout_id: uuid.UUID) -> str:
    return f"payout_reserve:{payout_id}"


def payout_release_key(payout_id: uuid.UUID) -> str:
    return f"payout_release:{payout_id}"


@dataclass(frozen=True)
class Posting:
    account: str
    entry_type: LedgerEntryType
    amount_santim: int


class UnbalancedEvent(RuntimeError):
    """A bug: an event's postings do not sum to zero. Never shown to a client."""


async def post(
    session: AsyncSession,
    event_key: str,
    postings: Iterable[Posting],
    *,
    order_id: uuid.UUID | None = None,
    parcel_id: uuid.UUID | None = None,
    payment_id: uuid.UUID | None = None,
    refund_id: uuid.UUID | None = None,
    payout_id: uuid.UUID | None = None,
) -> bool:
    """Write one balanced event, in the caller's transaction. False if it was already written.

    Postings to the same account and type are merged; zero amounts are
    dropped.
    """
    merged: dict[tuple[str, LedgerEntryType], int] = defaultdict(int)
    for p in postings:
        merged[(p.account, p.entry_type)] += p.amount_santim
    if sum(merged.values()) != 0:
        raise UnbalancedEvent(f"{event_key} sums to {sum(merged.values())}")
    if await repository.event_exists(session, event_key):
        return False
    await repository.add_all(
        session,
        [
            LedgerEntry(
                event_key=event_key,
                account=account,
                entry_type=entry_type,
                amount_santim=amount,
                order_id=order_id,
                parcel_id=parcel_id,
                payment_id=payment_id,
                refund_id=refund_id,
                payout_id=payout_id,
            )
            for (account, entry_type), amount in merged.items()
            if amount != 0
        ],
    )
    return True


# ---------------------------------------------------------------------------
# Business events


async def record_capture(session: AsyncSession, order: Order, payment_id: uuid.UUID) -> bool:
    """The customer's money for ``order`` arrived at the payment gateway."""
    return await post(
        session,
        capture_key(order.id),
        [
            Posting(GATEWAY_ACCOUNT, T.ORDER_PAYMENT, -order.total_santim),
            Posting(customer_account(order.customer_id), T.ORDER_PAYMENT, order.total_santim),
        ],
        order_id=order.id,
        payment_id=payment_id,
    )


def _delivery_postings(order: Order) -> list[Posting]:
    courier_earning = order.courier_earning_santim if order.courier_id is not None else 0
    postings = [
        Posting(customer_account(order.customer_id), T.ORDER_PAYMENT, -order.total_santim),
        Posting(merchant_account(order.merchant_id), T.ORDER_PAYMENT, order.subtotal_santim),
        Posting(merchant_account(order.merchant_id), T.COMMISSION, -order.commission_santim),
        Posting(PLATFORM_ACCOUNT, T.COMMISSION, order.commission_santim),
        Posting(PLATFORM_ACCOUNT, T.COURIER_FEE, -courier_earning),
        Posting(
            PLATFORM_ACCOUNT,
            T.ORDER_PAYMENT,
            order.delivery_fee_santim + order.service_fee_santim - order.discount_santim,
        ),
    ]
    if order.courier_id is not None:
        postings.append(Posting(courier_account(order.courier_id), T.COURIER_FEE, courier_earning))
    return postings


async def record_delivery(session: AsyncSession, order: Order) -> bool:
    """Share a delivered order's money between merchant, courier and platform."""
    if order.status != OrderStatus.DELIVERED:
        raise ValueError("only a delivered order is settled")
    return await post(session, delivery_key(order.id), _delivery_postings(order), order_id=order.id)


async def record_refund(
    session: AsyncSession,
    *,
    refund_id: uuid.UUID,
    payment_id: uuid.UUID,
    amount_santim: int,
    customer_id: uuid.UUID,
    order: Order | None,
    parcel_id: uuid.UUID | None = None,
) -> bool:
    """Money owed back to the customer (see the module docstring for the three cases)."""
    customer = customer_account(customer_id)
    postings: list[Posting]
    delivered = order is not None and await repository.event_exists(session, delivery_key(order.id))
    if order is not None and delivered and amount_santim == order.total_santim:
        net: dict[str, int] = defaultdict(int)
        for p in _delivery_postings(order):
            if p.account != customer:
                net[p.account] += p.amount_santim
        postings = [Posting(account, T.REFUND, -amount) for account, amount in net.items()]
        postings.append(Posting(GATEWAY_ACCOUNT, T.REFUND, amount_santim))
    else:
        postings = [
            Posting(customer, T.REFUND, -amount_santim),
            Posting(GATEWAY_ACCOUNT, T.REFUND, amount_santim),
        ]
        if delivered:
            postings += [
                Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, -amount_santim),
                Posting(customer, T.ADJUSTMENT, amount_santim),
            ]
    return await post(
        session,
        refund_key(refund_id),
        postings,
        order_id=order.id if order is not None else None,
        parcel_id=parcel_id,
        payment_id=payment_id,
        refund_id=refund_id,
    )


# ---------------------------------------------------------------------------
# Parcels (AdamaGo Send). The sender's account holds the price from capture
# until the parcel is settled: delivered or returned (courier earning +
# platform commission), refunded, or kept as a cancellation fee by the courier.


async def record_parcel_capture(
    session: AsyncSession, parcel: ParcelOrder, payment_id: uuid.UUID
) -> bool:
    """The sender's money for the parcel arrived at the payment gateway."""
    return await post(
        session,
        parcel_capture_key(parcel.id),
        [
            Posting(GATEWAY_ACCOUNT, T.PARCEL_PAYMENT, -parcel.total_santim),
            Posting(customer_account(parcel.sender_user_id), T.PARCEL_PAYMENT, parcel.total_santim),
        ],
        parcel_id=parcel.id,
        payment_id=payment_id,
    )


async def record_parcel_delivery(session: AsyncSession, parcel: ParcelOrder) -> bool:
    """Delivered or returned: the courier earns ``courier_earning``, the platform the rest."""
    if parcel.status not in (ParcelStatus.DELIVERED, ParcelStatus.RETURNED):
        raise ValueError("only a delivered or returned parcel is settled")
    if parcel.courier_id is None:
        raise ValueError("a delivered parcel has a courier")
    return await post(
        session,
        parcel_delivery_key(parcel.id),
        [
            Posting(
                customer_account(parcel.sender_user_id), T.PARCEL_PAYMENT, -parcel.total_santim
            ),
            Posting(
                courier_account(parcel.courier_id), T.COURIER_FEE, parcel.courier_earning_santim
            ),
            Posting(PLATFORM_ACCOUNT, T.COMMISSION, parcel.commission_santim),
        ],
        parcel_id=parcel.id,
    )


async def record_parcel_cancellation_fee(
    session: AsyncSession, parcel: ParcelOrder, fee_santim: int
) -> bool:
    """The part of the price not refunded after a late cancel or a refusal: the courier's."""
    if parcel.courier_id is None or fee_santim <= 0:
        return False
    return await post(
        session,
        parcel_fee_key(parcel.id),
        [
            Posting(customer_account(parcel.sender_user_id), T.CANCELLATION_FEE, -fee_santim),
            Posting(courier_account(parcel.courier_id), T.CANCELLATION_FEE, fee_santim),
        ],
        parcel_id=parcel.id,
    )


async def record_parcel_failed_courier_pay(session: AsyncSession, parcel: ParcelOrder) -> bool:
    """An admin failed a picked-up parcel and refunded the sender: the platform pays the courier."""
    if parcel.courier_id is None:
        return False
    return await post(
        session,
        parcel_failed_key(parcel.id),
        [
            Posting(PLATFORM_ACCOUNT, T.COURIER_FEE, -parcel.courier_earning_santim),
            Posting(
                courier_account(parcel.courier_id), T.COURIER_FEE, parcel.courier_earning_santim
            ),
        ],
        parcel_id=parcel.id,
    )


async def sender_held_for_parcel(session: AsyncSession, parcel: ParcelOrder) -> int:
    """Money the sender paid for ``parcel`` that was neither settled nor refunded."""
    return await repository.parcel_balance(
        session, customer_account(parcel.sender_user_id), parcel.id
    )


async def record_parcel_settlement(
    session: AsyncSession, parcel: ParcelOrder, choice: ParcelSettlementChoice
) -> int:
    """Settle what the sender still holds for the failed ``parcel``; returns it (0: none)."""
    held = await sender_held_for_parcel(session, parcel)
    if held <= 0:
        return 0
    postings = [Posting(customer_account(parcel.sender_user_id), T.PARCEL_PAYMENT, -held)]
    if choice == ParcelSettlementChoice.COMPENSATE_COURIER and parcel.courier_id is not None:
        earning = parcel.courier_earning_santim
        postings += [
            Posting(courier_account(parcel.courier_id), T.COURIER_FEE, earning),
            Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, held - earning),
        ]
    else:
        postings.append(Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, held))
    await post(session, parcel_settlement_key(parcel.id), postings, parcel_id=parcel.id)
    return held


async def record_parcel_goodwill(
    session: AsyncSession, parcel: ParcelOrder, refund_id: uuid.UUID, amount_santim: int
) -> bool:
    """The platform funds an admin's goodwill refund of ``parcel``."""
    return await post(
        session,
        parcel_goodwill_key(refund_id),
        [
            Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, -amount_santim),
            Posting(customer_account(parcel.sender_user_id), T.ADJUSTMENT, amount_santim),
        ],
        parcel_id=parcel.id,
        refund_id=refund_id,
    )


async def customer_held_for_order(session: AsyncSession, order: Order) -> int:
    """Money the customer paid for ``order`` that was neither delivered nor refunded."""
    return await repository.order_balance(session, customer_account(order.customer_id), order.id)


async def record_settlement(
    session: AsyncSession, order: Order, choice: SettlementChoice, *, picked_up: bool
) -> int:
    """Settle what the customer still holds for ``order``; returns the amount settled (0: none)."""
    held = await customer_held_for_order(session, order)
    if held <= 0:
        return 0
    postings = [Posting(customer_account(order.customer_id), T.ORDER_PAYMENT, -held)]
    if choice == SettlementChoice.RETAIN_PLATFORM:
        postings.append(Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, held))
    else:
        merchant = merchant_account(order.merchant_id)
        postings += [
            Posting(merchant, T.ORDER_PAYMENT, order.subtotal_santim),
            Posting(merchant, T.COMMISSION, -order.commission_santim),
            Posting(PLATFORM_ACCOUNT, T.COMMISSION, order.commission_santim),
            Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, held - order.subtotal_santim),
        ]
        if picked_up and order.courier_id is not None:
            postings += [
                Posting(
                    courier_account(order.courier_id), T.COURIER_FEE, order.courier_earning_santim
                ),
                Posting(PLATFORM_ACCOUNT, T.COURIER_FEE, -order.courier_earning_santim),
            ]
    await post(session, settlement_key(order.id), postings, order_id=order.id)
    return held


async def customer_balances(session: AsyncSession, page: PageParams) -> Page[CustomerBalanceOut]:
    """Customer accounts with a non-zero balance: paid, neither delivered nor refunded."""
    rows = await repository.nonzero_balances(
        session, CUSTOMER_ACCOUNT_PREFIX, limit=page.fetch_limit, offset=page.offset
    )
    return page.build(
        [
            CustomerBalanceOut(
                customer_id=uuid.UUID(account.removeprefix(CUSTOMER_ACCOUNT_PREFIX)),
                balance_santim=amount,
            )
            for account, amount in rows
        ]
    )


def _reservation(account: str, amount_santim: int) -> list[Posting]:
    return [
        Posting(account, T.PAYOUT_RESERVE, -amount_santim),
        Posting(PAYOUTS_PENDING_ACCOUNT, T.PAYOUT_RESERVE, amount_santim),
    ]


async def reserve_payout(
    session: AsyncSession, payout_id: uuid.UUID, account: str, amount_santim: int
) -> bool:
    """Take a requested payout's amount out of the party's balance. False if already done."""
    return await post(
        session,
        payout_reserve_key(payout_id),
        _reservation(account, amount_santim),
        payout_id=payout_id,
    )


async def release_payout(
    session: AsyncSession, payout_id: uuid.UUID, account: str, amount_santim: int
) -> bool:
    """Give a failed or cancelled payout's reserved amount back to the party."""
    return await post(
        session,
        payout_release_key(payout_id),
        _reservation(account, -amount_santim),
        payout_id=payout_id,
    )


async def record_payout(
    session: AsyncSession,
    payout_id: uuid.UUID,
    account: str,
    amount_santim: int,
    fee_santim: int = 0,
) -> bool:
    """A reserved payout was sent: the party got ``amount - fee``, the platform keeps the fee."""
    return await post(
        session,
        payout_key(payout_id),
        [
            *_reservation(account, -amount_santim),
            Posting(account, T.PAYOUT, -amount_santim),
            Posting(GATEWAY_ACCOUNT, T.PAYOUT, amount_santim - fee_santim),
            Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, fee_santim),
        ],
        payout_id=payout_id,
    )


async def record_courier_bonus(
    session: AsyncSession, bonus_id: uuid.UUID, courier_id: uuid.UUID, amount_santim: int
) -> bool:
    """The platform pays a courier a bonus: all of it is the courier's."""
    return await post(
        session,
        courier_bonus_key(bonus_id),
        [
            Posting(PLATFORM_ACCOUNT, T.ADJUSTMENT, -amount_santim),
            Posting(courier_account(courier_id), T.ADJUSTMENT, amount_santim),
        ],
    )


async def balance(session: AsyncSession, account: str) -> int:
    return await repository.balance(session, account)


async def held(
    session: AsyncSession, accounts: Sequence[str], settled_before: datetime
) -> dict[str, int]:
    """Per account, money of recent, disputed or being refunded jobs (``repository.held``)."""
    return await repository.held(session, accounts, settled_before)


async def has_entries(session: AsyncSession, account: str) -> bool:
    return await repository.has_entries(session, account)


async def lock_account(session: AsyncSession, account: str) -> None:
    await repository.lock_account(session, account)


# ---------------------------------------------------------------------------
# Earnings


@dataclass
class DayEarnings:
    day: date
    order_count: int = 0
    gross_santim: int = 0
    commission_santim: int = 0
    refunds_santim: int = 0
    adjustments_santim: int = 0
    payouts_santim: int = 0
    # Couriers: parcels credited, what they earned and cancellation fees (all in net).
    parcel_count: int = 0
    parcel_santim: int = 0
    cancellation_fee_santim: int = 0

    @property
    def net_santim(self) -> int:
        return (
            self.gross_santim
            - self.commission_santim
            + self.refunds_santim
            + self.adjustments_santim
        )


def local_range_utc(start: date, end: date) -> tuple[datetime, datetime]:
    """Where local (Africa/Addis_Ababa) day ``start`` begins and the day after ``end`` begins."""
    return (
        datetime.combine(start, time.min, tzinfo=LOCAL_TIMEZONE),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=LOCAL_TIMEZONE),
    )


async def daily_earnings(
    session: AsyncSession, account: str, gross_type: LedgerEntryType, start: date, end: date
) -> list[DayEarnings]:
    """One row per local day from ``start`` to ``end`` (inclusive), days without entries too.

    ``gross_type`` is what the party earns from: ``order_payment`` for a
    merchant, ``courier_fee`` for a courier; ``order_count`` counts the
    orders credited with it that day.
    """
    days = {
        start + timedelta(days=i): DayEarnings(start + timedelta(days=i))
        for i in range((end - start).days + 1)
    }
    range_start, range_end = local_range_utc(start, end)
    for row in await repository.daily_totals(session, account, range_start, range_end):
        day = days.get(row.day)
        if day is None:  # only if the clock and the zone disagree at the edges
            continue
        match row.entry_type:
            case _ if row.entry_type == gross_type:
                day.gross_santim += row.amount_santim
                day.order_count += row.credited_orders
            case T.COMMISSION:
                day.commission_santim -= row.amount_santim
            case T.REFUND:
                day.refunds_santim += row.amount_santim
            case T.ADJUSTMENT:
                day.adjustments_santim += row.amount_santim
            case T.PAYOUT:
                day.payouts_santim -= row.amount_santim
            case T.PAYOUT_RESERVE:
                pass  # money set aside for a payout is neither earned nor paid yet
            case _:
                day.adjustments_santim += row.amount_santim
    return [days[d] for d in sorted(days)]


async def _add_parcel_split(
    session: AsyncSession, account: str, days: list[DayEarnings], start: date, end: date
) -> None:
    """Fill each day's parcel count, parcel earnings and cancellation fees."""
    by_day = {d.day: d for d in days}
    range_start, range_end = local_range_utc(start, end)
    for row in await repository.daily_parcel_totals(session, account, range_start, range_end):
        day = by_day.get(row.day)
        if day is None:
            continue
        if row.entry_type == T.COURIER_FEE:
            day.parcel_santim += row.amount_santim
            day.parcel_count += row.credited_parcels
        elif row.entry_type == T.CANCELLATION_FEE:
            day.cancellation_fee_santim += row.amount_santim


async def courier_parcel_earnings(
    session: AsyncSession, user: User, page: PageParams
) -> Page[CourierParcelEarningOut]:
    """The courier's parcel credits, newest first: one line per parcel earning or fee."""
    courier = await couriers_repository.get_by_user(session, user.id)
    if courier is None:
        raise CourierNotFound()
    entries = await repository.parcel_credits(
        session,
        courier_account(courier.id),
        (T.COURIER_FEE, T.CANCELLATION_FEE),
        limit=page.fetch_limit,
        offset=page.offset,
    )
    parcels = await parcels_repository.get_many(
        session, {e.parcel_id for e in entries if e.parcel_id is not None}
    )
    items = []
    for entry in entries:
        parcel = parcels.get(entry.parcel_id) if entry.parcel_id else None
        if parcel is None:
            continue
        items.append(
            CourierParcelEarningOut(
                id=entry.id,
                parcel_id=parcel.id,
                short_code=parcel.short_code,
                kind=(
                    ParcelEarningKind.CANCELLATION_FEE
                    if entry.entry_type == T.CANCELLATION_FEE
                    else ParcelEarningKind.PARCEL
                ),
                outcome=parcel.status,
                size=parcel.size,
                amount_santim=entry.amount_santim,
                earned_at=entry.created_at,
            )
        )
    return page.build(items)


MAX_RANGE_DAYS = 366


def _check_range(start: date, end: date) -> None:
    if start > end or (end - start).days + 1 > MAX_RANGE_DAYS:
        raise InvalidDateRange(
            details={"from": start.isoformat(), "to": end.isoformat(), "max_days": MAX_RANGE_DAYS}
        )


def _totals(days: list[DayEarnings]) -> EarningsTotalsOut:
    return EarningsTotalsOut(
        order_count=sum(d.order_count for d in days),
        gross_santim=sum(d.gross_santim for d in days),
        commission_santim=sum(d.commission_santim for d in days),
        refunds_santim=sum(d.refunds_santim for d in days),
        adjustments_santim=sum(d.adjustments_santim for d in days),
        net_santim=sum(d.net_santim for d in days),
        payouts_santim=sum(d.payouts_santim for d in days),
        parcel_count=sum(d.parcel_count for d in days),
        parcel_santim=sum(d.parcel_santim for d in days),
        cancellation_fee_santim=sum(d.cancellation_fee_santim for d in days),
    )


def _day_out(day: DayEarnings) -> EarningsDayOut:
    return EarningsDayOut(
        date=day.day,
        order_count=day.order_count,
        gross_santim=day.gross_santim,
        commission_santim=day.commission_santim,
        refunds_santim=day.refunds_santim,
        adjustments_santim=day.adjustments_santim,
        net_santim=day.net_santim,
        payouts_santim=day.payouts_santim,
        parcel_count=day.parcel_count,
        parcel_santim=day.parcel_santim,
        cancellation_fee_santim=day.cancellation_fee_santim,
    )


async def _earnings(
    session: AsyncSession,
    account: str,
    gross_type: LedgerEntryType,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    start: date,
    end: date,
) -> EarningsOut:
    _check_range(start, end)
    days = await daily_earnings(session, account, gross_type, start, end)
    if party_type == PayoutPartyType.COURIER:
        await _add_parcel_split(session, account, days, start, end)
    open_payouts = await payouts_repository.open_totals(session, party_type, party_id)
    return EarningsOut(
        from_date=start,
        to_date=end,
        days=[_day_out(d) for d in days],
        totals=_totals(days),
        pending_payout_santim=await balance(session, account) + open_payouts.reserved,
        requested_payout_santim=open_payouts.total,
    )


async def merchant_earnings(
    session: AsyncSession, user: User, merchant_id: uuid.UUID | None, start: date, end: date
) -> MerchantEarningsOut:
    """The earnings of the merchant ``user`` owns (``merchant_id``, or their only one)."""
    merchant = await merchants_service.resolve_staff_merchant(session, user, merchant_id)
    out = await _earnings(
        session,
        merchant_account(merchant.id),
        T.ORDER_PAYMENT,
        PayoutPartyType.MERCHANT,
        merchant.id,
        start,
        end,
    )
    return MerchantEarningsOut(merchant_id=merchant.id, **out.model_dump())


async def courier_earnings(
    session: AsyncSession, user: User, start: date, end: date
) -> CourierEarningsOut:
    courier = await couriers_repository.get_by_user(session, user.id)
    if courier is None:
        raise CourierNotFound()
    out = await _earnings(
        session,
        courier_account(courier.id),
        T.COURIER_FEE,
        PayoutPartyType.COURIER,
        courier.id,
        start,
        end,
    )
    return CourierEarningsOut(courier_id=courier.id, **out.model_dump())
