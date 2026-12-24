"""AdamaGo Send: customers send parcels from a pickup point to a recipient.

**Quote** (``POST /parcels/quote``) prices a parcel of one size between two
points. Both must be inside an active delivery zone (422
``PICKUP_NOT_SERVED`` / ``DROPOFF_NOT_SERVED``); the road distance is the
straight line times checkout's road factor, and over
``max_delivery_distance_km`` it is 422 ``PARCEL_TOO_FAR``. The price
(``pricing.price_parcel``) and the eligible vehicle types are kept in Redis
for ``QUOTE_TTL_SECONDS`` under a new ``quote_id``.

**Create** (``POST /parcels``) needs an ``Idempotency-Key`` and a verified
phone. It checks the details (phones, declared value, the prohibited items
confirmation, photos), then uses the quote up and creates the parcel in
``pending_payment`` with exactly the quoted amounts. A missing, expired,
foreign or used quote, or one priced with settings that changed since, is
409 ``QUOTE_EXPIRED``: the client quotes again.

Both are refused with 403 ``PARCELS_DISABLED`` while the ``parcels.enabled``
setting is off. Payment and dispatch are later tasks.
"""

import secrets
import uuid
from datetime import date, datetime, time, timedelta
from typing import Final

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.pagination import Page, PageParams
from app.core.phone import InvalidPhone, normalize_phone
from app.modules.addresses.repository import point
from app.modules.audit.errors import InvalidDateRange
from app.modules.audit.service import LOCAL_TIMEZONE
from app.modules.checkout.service import road_distance_m
from app.modules.idempotency import service as idempotency
from app.modules.orders.models import ActorRole
from app.modules.parcels import attention, codes, flow, quote_store, repository
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.errors import (
    DeclaredValueTooHigh,
    DropoffNotServed,
    ParcelNotFound,
    ParcelsDisabled,
    ParcelTooFar,
    PickupNotServed,
    ProhibitedItemsNotConfirmed,
    QuoteExpired,
    RecipientIsSender,
)
from app.modules.parcels.models import (
    ParcelAttention,
    ParcelOrder,
    ParcelSize,
    ParcelStatus,
    ParcelStatusHistory,
)
from app.modules.parcels.pricing import eligible_vehicle_types, price_parcel, size_pricing
from app.modules.parcels.quote_store import QUOTE_TTL_SECONDS, QuotedPoint, StoredParcelQuote
from app.modules.parcels.schemas import (
    AdminParcelSummaryOut,
    ParcelConfigOut,
    ParcelConfigSizeOut,
    ParcelCreateIn,
    ParcelDetailOut,
    ParcelDropoffOut,
    ParcelLocationOut,
    ParcelOut,
    ParcelQuoteIn,
    ParcelQuoteOut,
    ParcelStatusChangeOut,
    ParcelSummaryOut,
)
from app.modules.platform_settings.schemas import PlatformSettingsSnapshot
from app.modules.platform_settings.service import get_current_settings
from app.modules.uploads.models import UploadPurpose
from app.modules.uploads.service import require_confirmed
from app.modules.users import repository as users_repository
from app.modules.users.models import User
from app.modules.zones.service import is_point_served

METERS_PER_KM = 1_000
IDEMPOTENCY_SCOPE = "parcels.create"

# Parcel short codes: "AS-" and 5 characters without look-alikes (0/O, 1/I/L, U/V).
SHORT_CODE_PREFIX = "AS-"
SHORT_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTWXYZ"
SHORT_CODE_LENGTH = 5
SHORT_CODE_ATTEMPTS = 5
# Between pickup and hand-over: the recipient's delivery code is in force.
_CARRIED: Final = frozenset(
    {ParcelStatus.PICKED_UP, ParcelStatus.ON_THE_WAY, ParcelStatus.AT_DROPOFF}
)


def new_short_code() -> str:
    suffix = "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(SHORT_CODE_LENGTH))
    return SHORT_CODE_PREFIX + suffix


async def _enabled_settings(session: AsyncSession, redis: Redis) -> PlatformSettingsSnapshot:
    settings = await get_current_settings(session, redis)
    if not settings.parcels.enabled:
        raise ParcelsDisabled()
    return settings


async def config(session: AsyncSession, redis: Redis) -> ParcelConfigOut:
    """Whether parcels are on, with the fees and limits the sender sees before sending."""
    parcels = (await get_current_settings(session, redis)).parcels
    return ParcelConfigOut(
        enabled=parcels.enabled,
        cancellation_fee_santim=parcels.cancellation_fee_santim,
        max_declared_value_santim=parcels.max_declared_value_santim,
        free_wait_min=parcels.free_wait_min,
        sizes={
            size: ParcelConfigSizeOut(base_fee_santim=size_pricing(size, parcels).base_fee_santim)
            for size in ParcelSize
        },
    )


# ---------------------------------------------------------------------------
# Quote


async def quote(
    session: AsyncSession, redis: Redis, sender: User, now: datetime, data: ParcelQuoteIn
) -> ParcelQuoteOut:
    settings = await _enabled_settings(session, redis)
    pickup = (data.pickup.latitude, data.pickup.longitude)
    dropoff = (data.dropoff.latitude, data.dropoff.longitude)
    if not await is_point_served(session, *pickup):
        raise PickupNotServed()
    if not await is_point_served(session, *dropoff):
        raise DropoffNotServed()

    distance_m = road_distance_m(
        await repository.straight_line_distance_m(session, pickup, dropoff)
    )
    max_distance_m = int(settings.max_delivery_distance_km * METERS_PER_KM)
    if distance_m > max_distance_m:
        raise ParcelTooFar(details={"distance_m": distance_m, "max_distance_m": max_distance_m})

    price = price_parcel(distance_m, data.size, settings.parcels)
    stored = StoredParcelQuote(
        quote_id=uuid.uuid4(),
        sender_user_id=sender.id,
        expires_at=now + timedelta(seconds=QUOTE_TTL_SECONDS),
        size=data.size,
        pickup=QuotedPoint(latitude=pickup[0], longitude=pickup[1]),
        dropoff=QuotedPoint(latitude=dropoff[0], longitude=dropoff[1]),
        distance_m=distance_m,
        base_fee_santim=price.base_fee_santim,
        distance_fee_santim=price.distance_fee_santim,
        total_santim=price.total_santim,
        courier_earning_santim=price.courier_earning_santim,
        commission_santim=price.commission_santim,
        settings_version=settings.version,
        eligible_vehicle_types=eligible_vehicle_types(distance_m, data.size, settings.parcels),
    )
    await quote_store.save(redis, stored)
    return ParcelQuoteOut(
        quote_id=stored.quote_id,
        expires_at=stored.expires_at,
        size=stored.size,
        distance_m=stored.distance_m,
        base_fee_santim=stored.base_fee_santim,
        distance_fee_santim=stored.distance_fee_santim,
        total_santim=stored.total_santim,
        settings_version=stored.settings_version,
        eligible_vehicle_types=stored.eligible_vehicle_types,
    )


# ---------------------------------------------------------------------------
# Create


def _phone(raw: str, field: str) -> str:
    try:
        return normalize_phone(raw)
    except InvalidPhone as exc:
        raise InvalidPhone(details={"field": field}) from exc


async def _check_photos(session: AsyncSession, sender: User, keys: list[str]) -> list[str]:
    unique = list(dict.fromkeys(keys))
    for key in unique:
        await require_confirmed(session, sender, key, UploadPurpose.PARCEL_PHOTO)
    return unique


async def _insert(session: AsyncSession, parcel: ParcelOrder) -> ParcelOrder:
    for _ in range(SHORT_CODE_ATTEMPTS):
        parcel.short_code = new_short_code()
        try:
            return await repository.add(session, parcel)
        except repository.ShortCodeTaken:
            continue
    raise RuntimeError("could not find a free parcel short code")


async def create(
    session: AsyncSession,
    redis: Redis,
    sender: User,
    now: datetime,
    idempotency_key: str,
    data: ParcelCreateIn,
) -> ParcelDetailOut:
    settings = await _enabled_settings(session, redis)
    claim = await idempotency.begin(
        session,
        user_id=sender.id,
        scope=IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        now=now,
    )
    if claim.replay is not None:
        return ParcelDetailOut.model_validate(claim.replay)

    stored = await quote_store.load(redis, data.quote_id)
    if (
        stored is None
        or stored.sender_user_id != sender.id
        or stored.expires_at <= now
        or stored.settings_version != settings.version
    ):
        raise QuoteExpired()

    if not data.prohibited_items_confirmed:
        raise ProhibitedItemsNotConfirmed()
    max_value = settings.parcels.max_declared_value_santim
    if data.declared_value_santim > max_value:
        raise DeclaredValueTooHigh(
            details={
                "declared_value_santim": data.declared_value_santim,
                "max_declared_value_santim": max_value,
            }
        )
    pickup_phone = _phone(data.pickup.contact_phone, "pickup.contact_phone")
    recipient_phone = _phone(data.dropoff.recipient_phone, "dropoff.recipient_phone")
    if recipient_phone == sender.phone:
        raise RecipientIsSender()
    dropoff_phone = (
        _phone(data.dropoff.contact_phone, "dropoff.contact_phone")
        if data.dropoff.contact_phone is not None
        else recipient_phone
    )
    photo_keys = await _check_photos(session, sender, data.photo_keys)
    recipient = await users_repository.get_by_phone(session, recipient_phone)

    # Last: a request refused above leaves the quote for a corrected retry.
    if not await quote_store.consume(redis, data.quote_id):
        raise QuoteExpired()

    parcel = await _insert(
        session,
        ParcelOrder(
            sender_user_id=sender.id,
            recipient_user_id=recipient.id if recipient is not None else None,
            status=ParcelStatus.PENDING_PAYMENT,
            size=stored.size,
            pickup_location=point(stored.pickup.latitude, stored.pickup.longitude),
            pickup_address_text=data.pickup.address_text,
            pickup_landmark=data.pickup.landmark,
            pickup_instructions=data.pickup.instructions,
            pickup_contact_name=data.pickup.contact_name,
            pickup_contact_phone=pickup_phone,
            dropoff_location=point(stored.dropoff.latitude, stored.dropoff.longitude),
            dropoff_address_text=data.dropoff.address_text,
            dropoff_landmark=data.dropoff.landmark,
            dropoff_instructions=data.dropoff.instructions,
            dropoff_contact_name=data.dropoff.contact_name or data.dropoff.recipient_name,
            dropoff_contact_phone=dropoff_phone,
            recipient_name=data.dropoff.recipient_name,
            recipient_phone=recipient_phone,
            description=data.description,
            declared_value_santim=data.declared_value_santim,
            photo_keys=photo_keys,
            prohibited_items_confirmed_at=now,
            distance_m=stored.distance_m,
            base_fee_santim=stored.base_fee_santim,
            distance_fee_santim=stored.distance_fee_santim,
            total_santim=stored.total_santim,
            courier_earning_santim=stored.courier_earning_santim,
            commission_santim=stored.commission_santim,
            settings_version=stored.settings_version,
        ),
    )
    created = ParcelStatusHistory(
        parcel_id=parcel.id,
        from_status=None,
        to_status=ParcelStatus.PENDING_PAYMENT,
        actor_user_id=sender.id,
        actor_role=ActorRole.CUSTOMER,
    )
    await repository.add_history(session, created)
    out = detail_out(parcel, [created])
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out


# ---------------------------------------------------------------------------
# Sender views


def _fields(parcel: ParcelOrder) -> dict[str, object]:
    return ParcelOut(
        id=parcel.id,
        short_code=parcel.short_code,
        status=parcel.status,
        size=parcel.size,
        pickup=ParcelLocationOut(
            latitude=parcel.pickup_latitude,
            longitude=parcel.pickup_longitude,
            address_text=parcel.pickup_address_text,
            landmark=parcel.pickup_landmark,
            instructions=parcel.pickup_instructions,
            contact_name=parcel.pickup_contact_name,
            contact_phone=parcel.pickup_contact_phone,
        ),
        dropoff=ParcelDropoffOut(
            latitude=parcel.dropoff_latitude,
            longitude=parcel.dropoff_longitude,
            address_text=parcel.dropoff_address_text,
            landmark=parcel.dropoff_landmark,
            instructions=parcel.dropoff_instructions,
            contact_name=parcel.dropoff_contact_name,
            contact_phone=parcel.dropoff_contact_phone,
            recipient_name=parcel.recipient_name,
            recipient_phone=parcel.recipient_phone,
        ),
        description=parcel.description,
        declared_value_santim=parcel.declared_value_santim,
        photo_keys=list(parcel.photo_keys),
        prohibited_items_confirmed_at=parcel.prohibited_items_confirmed_at,
        distance_m=parcel.distance_m,
        base_fee_santim=parcel.base_fee_santim,
        distance_fee_santim=parcel.distance_fee_santim,
        total_santim=parcel.total_santim,
        settings_version=parcel.settings_version,
        cancel_reason=parcel.cancel_reason,
        created_at=parcel.created_at,
        updated_at=parcel.updated_at,
        cancellation_fee_santim=parcel.cancellation_fee_santim,
        refusal_reason=parcel.refusal_reason,
        **flow.sender_codes(parcel),
        test_delivery_code=_test_delivery_code(parcel),
    ).model_dump()


def _test_delivery_code(parcel: ParcelOrder) -> str | None:
    """On test servers, whose SMS goes only to the log, the sender sees the recipient's code."""
    if not get_settings().otp_show_code or parcel.status not in _CARRIED:
        return None
    return codes.current(parcel, CodeKind.DELIVERY)


def detail_out(parcel: ParcelOrder, history: list[ParcelStatusHistory]) -> ParcelDetailOut:
    return ParcelDetailOut.model_validate(
        {
            **_fields(parcel),
            "history": [
                ParcelStatusChangeOut(
                    from_status=row.from_status,
                    to_status=row.to_status,
                    actor_role=row.actor_role,
                    reason=row.reason,
                    created_at=row.created_at,
                )
                for row in history
            ],
        }
    )


def _summary_fields(parcel: ParcelOrder) -> dict[str, object]:
    return {
        "id": parcel.id,
        "short_code": parcel.short_code,
        "status": parcel.status,
        "size": parcel.size,
        "pickup_address_text": parcel.pickup_address_text,
        "dropoff_address_text": parcel.dropoff_address_text,
        "recipient_name": parcel.recipient_name,
        "total_santim": parcel.total_santim,
        "created_at": parcel.created_at,
    }


async def list_parcels(
    session: AsyncSession, sender: User, page: PageParams
) -> Page[ParcelSummaryOut]:
    rows = await repository.list_for_sender(
        session, sender.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([ParcelSummaryOut.model_validate(_summary_fields(p)) for p in rows])


async def get_parcel(session: AsyncSession, sender: User, parcel_id: uuid.UUID) -> ParcelDetailOut:
    parcel = await repository.get_for_sender(session, sender.id, parcel_id)
    if parcel is None:
        raise ParcelNotFound()
    return detail_out(parcel, await repository.list_history(session, parcel.id))


# ---------------------------------------------------------------------------
# Admin


def _local_day_utc(day: date) -> tuple[datetime, datetime]:
    """The UTC instants where ``day`` in Africa/Addis_Ababa starts and the next day starts."""
    start = datetime.combine(day, time.min, tzinfo=LOCAL_TIMEZONE)
    return start, start + timedelta(days=1)


async def list_admin_parcels(
    session: AsyncSession,
    page: PageParams,
    *,
    status: ParcelStatus | None = None,
    size: ParcelSize | None = None,
    sender_user_id: uuid.UUID | None = None,
    short_code: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    courier_id: uuid.UUID | None = None,
    needs_attention: bool = False,
    attention_kind: ParcelAttention | None = None,
    now: datetime,
) -> Page[AdminParcelSummaryOut]:
    """``from_date`` / ``to_date``: the day the parcel was created in Addis Ababa, inclusive.

    ``needs_attention`` (or an ``attention_kind``) lists the attention queue
    (``attention``), oldest first.
    """
    if from_date and to_date and from_date > to_date:
        raise InvalidDateRange()
    rows = await repository.list_for_admin(
        session,
        status=status,
        size=size,
        sender_user_id=sender_user_id,
        short_code=short_code.strip().upper() if short_code else None,
        created_from=_local_day_utc(from_date)[0] if from_date else None,
        created_before=_local_day_utc(to_date)[1] if to_date else None,
        courier_id=courier_id,
        needs_attention=needs_attention,
        attention_kind=attention_kind,
        now=now,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    items = []
    for p, searching_since in rows:
        kind, reason, since = attention.attention_of(p, searching_since, now)
        items.append(
            AdminParcelSummaryOut.model_validate(
                {
                    **_summary_fields(p),
                    "sender_user_id": p.sender_user_id,
                    "recipient_user_id": p.recipient_user_id,
                    "recipient_phone": p.recipient_phone,
                    "distance_m": p.distance_m,
                    "courier_earning_santim": p.courier_earning_santim,
                    "commission_santim": p.commission_santim,
                    "settings_version": p.settings_version,
                    "courier_id": p.courier_id,
                    "needs_attention": kind is not None,
                    "attention": kind,
                    "needs_attention_reason": reason,
                    "needs_attention_at": since,
                }
            )
        )
    return page.build(items)
