"""Calls and rows shared by the paid parcel flow tests.

Every request runs at ``NOW`` (``fixed_now``); the engine and the services
called directly use it too, so offers and waits line up with the API.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.addresses.repository import point as db_point
from app.modules.browse.router import utc_now
from app.modules.couriers.models import Courier, CourierStatus, VehicleType
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.jobs import AdvanceResult
from app.modules.dispatch.models import DeliveryOffer, JobKind
from app.modules.dispatch.service import DISPATCHER
from app.modules.ledger.models import LedgerEntry
from app.modules.parcels import codes
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelEvent, ParcelOrder, ParcelStatusHistory
from app.modules.payments import repository as payments_repository
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment, Refund
from app.modules.payments.providers import FakeOutcome, FakeProvider
from app.modules.uploads.models import UploadPurpose
from app.modules.users.models import User, UserRole
from tests.factories import make_user_factory
from tests.modules.couriers.helpers import confirmed_upload, insert_courier
from tests.modules.parcels.helpers import (
    API,
    DROPOFF_POINT,
    PICKUP_POINT,
    WEDNESDAY_10_00,
    create_body,
    create_parcel,
    quote_id,
)

NOW: Final = WEDNESDAY_10_00
COURIER_URL: Final = f"{API}/courier"
PARCEL_OFFER_URL: Final = f"{COURIER_URL}/parcel-offers/current"
CURRENT_PARCEL_URL: Final = f"{COURIER_URL}/parcels/current"
INITIATE_URL: Final = f"{API}/payments/initiate"
TRACK_URL: Final = f"{API}/public/parcels/track"
KM_IN_LATITUDE: Final = 1 / 111.2

CANCELLATION_FEE: Final = 3_000
FREE_WAIT_MIN: Final = 10
WAIT_FEE_PER_MIN: Final = 200
RETURN_FEE_BPS: Final = 5_000
ON_FOOT_MAX_KM: Final = 2
FLOW_SETTINGS: Final[dict[str, Any]] = {
    "enabled": True,
    "cancellation_fee_santim": CANCELLATION_FEE,
    "free_wait_min": FREE_WAIT_MIN,
    "wait_fee_per_min_santim": WAIT_FEE_PER_MIN,
    "return_fee_bps": RETURN_FEE_BPS,
    "on_foot_max_km": ON_FOOT_MAX_KM,
}


def courier_url(parcel_id: object, action: str) -> str:
    return f"{COURIER_URL}/parcels/{parcel_id}/{action}"


def offer_url(offer_id: object, action: str) -> str:
    return f"{COURIER_URL}/parcel-offers/{offer_id}/{action}"


def admin_url(parcel_id: object, action: str | None = None) -> str:
    base = f"{API}/admin/parcels/{parcel_id}"
    return f"{base}/{action}" if action else base


def cancel_url(parcel_id: object) -> str:
    return f"{API}/parcels/{parcel_id}/cancel"


def at(app: FastAPI, moment: datetime) -> None:
    """Requests from now on run at ``moment``."""
    app.dependency_overrides[utc_now] = lambda: moment


def minutes_later(minutes: float) -> datetime:
    return NOW + timedelta(minutes=minutes)


# ---------------------------------------------------------------------------
# Sender: create and pay


async def new_parcel(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    size: str = "small",
    dropoff: tuple[float, float] = DROPOFF_POINT,
    **overrides: Any,
) -> uuid.UUID:
    """A parcel in ``pending_payment``."""
    body = create_body(await quote_id(client, headers, size=size, dropoff=dropoff), **overrides)
    response = await create_parcel(client, headers, body)
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


async def initiate(client: AsyncClient, headers: dict[str, str], parcel_id: uuid.UUID) -> Any:
    response = await client.post(
        INITIATE_URL,
        json={"parcel_id": str(parcel_id)},
        headers={**headers, "Idempotency-Key": uuid7().hex},
    )
    return response


async def current_payment(session: AsyncSession, parcel_id: uuid.UUID) -> Payment:
    payment = await payments_repository.payment_for_parcel(session, parcel_id)
    assert payment is not None
    await session.refresh(payment)
    return payment


async def pay(
    client: AsyncClient,
    session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    parcel_id: uuid.UUID,
    outcome: FakeOutcome = FakeOutcome.SUCCESS,
) -> Payment:
    """Initiate the parcel's payment through the API, then apply the fake provider's verdict
    as the webhook would."""
    response = await initiate(client, headers, parcel_id)
    assert response.status_code == 200, response.text
    payment = await current_payment(session, parcel_id)
    await fake.complete(payment.tx_ref, outcome)
    return await payments_service.verify_and_apply(session, fake, payment, NOW)


async def paid_parcel(
    client: AsyncClient,
    session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    **kwargs: Any,
) -> uuid.UUID:
    """A paid parcel, ``searching_courier``."""
    parcel_id = await new_parcel(client, headers, **kwargs)
    await pay(client, session, headers, fake, parcel_id)
    return parcel_id


# ---------------------------------------------------------------------------
# Couriers and the engine


@dataclass
class OnShift:
    user: User
    courier: Courier


async def add_courier(
    session: AsyncSession,
    geo: CourierGeo,
    *,
    vehicle: VehicleType = VehicleType.MOTORBIKE,
    km: float = 0.5,
    seen_at: datetime = NOW,
) -> OnShift:
    """An approved courier online ``km`` north of the pickup point."""
    user = await make_user_factory(session)(role=UserRole.COURIER)
    courier = await insert_courier(
        session, user, status=CourierStatus.APPROVED, vehicle_type=vehicle, with_documents=False
    )
    latitude, longitude = PICKUP_POINT[0] + km * KM_IN_LATITUDE, PICKUP_POINT[1]
    courier.is_online = True
    courier.last_location = db_point(latitude, longitude)
    courier.last_location_at = seen_at
    await session.flush()
    await geo.update(courier.id, latitude, longitude)
    return OnShift(user, courier)


async def run_engine(
    session: AsyncSession, geo: CourierGeo, parcel_id: uuid.UUID, now: datetime = NOW
) -> AdvanceResult:
    return await DISPATCHER.advance(session, geo, JobKind.PARCEL, parcel_id, now)


async def offers_of(session: AsyncSession, parcel_id: uuid.UUID) -> list[DeliveryOffer]:
    result = await session.scalars(
        select(DeliveryOffer)
        .where(DeliveryOffer.parcel_id == parcel_id)
        .order_by(DeliveryOffer.round, DeliveryOffer.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def accept_through_api(
    client: AsyncClient,
    session: AsyncSession,
    geo: CourierGeo,
    parcel_id: uuid.UUID,
    on_shift: OnShift,
    headers: dict[str, str],
) -> dict[str, Any]:
    result = await run_engine(session, geo, parcel_id)
    assert result.offer is not None and result.offer.courier_id == on_shift.courier.id, result
    response = await client.post(offer_url(result.offer.id, "accept"), headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def photo(session: AsyncSession, owner: User) -> str:
    return await confirmed_upload(session, owner, purpose=UploadPurpose.PARCEL_COURIER_PHOTO)


# ---------------------------------------------------------------------------
# Reading back


async def fresh_parcel(session: AsyncSession, parcel_id: uuid.UUID) -> ParcelOrder:
    parcel = await session.scalar(
        select(ParcelOrder)
        .where(ParcelOrder.id == parcel_id)
        .execution_options(populate_existing=True)
    )
    assert parcel is not None
    return parcel


async def code_of(session: AsyncSession, parcel_id: uuid.UUID, kind: CodeKind) -> str:
    code = codes.current(await fresh_parcel(session, parcel_id), kind)
    assert code is not None
    return code


def wrong(code: str) -> str:
    return "1111" if code != "1111" else "2222"


async def statuses(session: AsyncSession, parcel_id: uuid.UUID) -> list[str]:
    rows = await session.scalars(
        select(ParcelStatusHistory)
        .where(ParcelStatusHistory.parcel_id == parcel_id)
        .order_by(ParcelStatusHistory.created_at, ParcelStatusHistory.id)
    )
    return [r.to_status.value for r in rows]


async def event_types(session: AsyncSession, parcel_id: uuid.UUID) -> list[str]:
    rows = await session.scalars(
        select(ParcelEvent)
        .where(ParcelEvent.parcel_id == parcel_id)
        .order_by(ParcelEvent.created_at, ParcelEvent.id)
    )
    return [r.event_type for r in rows]


async def refunds_of(session: AsyncSession, parcel_id: uuid.UUID) -> list[Refund]:
    rows = await session.scalars(
        select(Refund)
        .where(Refund.parcel_id == parcel_id)
        .order_by(Refund.created_at)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def ledger_of(session: AsyncSession, parcel_id: uuid.UUID) -> dict[str, int]:
    """Each account's net from this parcel's ledger entries (zeros left out)."""
    rows = await session.scalars(select(LedgerEntry).where(LedgerEntry.parcel_id == parcel_id))
    out: dict[str, int] = {}
    for row in rows:
        out[row.account] = out.get(row.account, 0) + row.amount_santim
    return {a: v for a, v in out.items() if v != 0}


@dataclass
class Assigned:
    parcel_id: uuid.UUID
    rider: OnShift
    headers: dict[str, str]


async def picked_up(client: AsyncClient, session: AsyncSession, a: Assigned) -> str:
    """Walk an assigned parcel to ``on_the_way``; returns the delivery code."""
    response = await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    assert response.status_code == 200, response.text
    response = await client.post(
        courier_url(a.parcel_id, "picked-up"),
        json={
            "pickup_code": await code_of(session, a.parcel_id, CodeKind.PICKUP),
            "photo_key": await photo(session, a.rider.user),
        },
        headers=a.headers,
    )
    assert response.status_code == 200, response.text
    return await code_of(session, a.parcel_id, CodeKind.DELIVERY)
