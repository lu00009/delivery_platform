"""POST /parcels: the quoted parcel in pending_payment, validation, idempotency, the flag."""

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.orders.models import ActorRole
from app.modules.parcels.models import ParcelOrder, ParcelStatus, ParcelStatusHistory
from app.modules.parcels.quote_store import KEY_PREFIX, QUOTE_TTL_SECONDS, StoredParcelQuote
from app.modules.uploads.models import UploadPurpose, UploadStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.couriers.helpers import confirmed_upload
from tests.modules.parcels.helpers import (
    FAR_DROPOFF_POINT,
    PARCELS_URL,
    WEDNESDAY_10_00,
    create_body,
    create_parcel,
    error_code,
    quote_id,
    request_quote,
    set_parcel_settings,
)

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")


async def parcel_count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(ParcelOrder)) or 0


def national(phone: str) -> str:
    """``+251911000001`` -> ``0911000001``."""
    return "0" + phone.removeprefix("+251")


# ---------------------------------------------------------------------------
# Success


async def test_creates_the_parcel_exactly_as_quoted(
    client: AsyncClient,
    headers: dict[str, str],
    sender: User,
    db_session: AsyncSession,
    redis: Redis,
) -> None:
    quote = (await request_quote(client, headers, size="medium", dropoff=FAR_DROPOFF_POINT)).json()
    raw = await redis.get(f"{KEY_PREFIX}{quote['quote_id']}")
    assert raw is not None
    stored = StoredParcelQuote.model_validate_json(raw)

    response = await create_parcel(client, headers, create_body(quote["quote_id"]))

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["short_code"].startswith("AS-") and len(body["short_code"]) == 8
    assert body["status"] == "pending_payment"
    assert body["size"] == "medium"
    for field in ("distance_m", "base_fee_santim", "distance_fee_santim", "total_santim"):
        assert body[field] == quote[field], field
    assert body["settings_version"] == quote["settings_version"]
    assert body["pickup"] == {
        "latitude": pytest.approx(stored.pickup.latitude),
        "longitude": pytest.approx(stored.pickup.longitude),
        "address_text": "Kebele 04, near Adama stadium",
        "landmark": "Green gate",
        "instructions": "Ask for Abebe",
        "contact_name": "Abebe Kebede",
        "contact_phone": "+251911000001",
    }
    # Without a drop-off contact, the recipient meets the courier.
    assert body["dropoff"]["recipient_name"] == "Hana Tesfaye"
    assert body["dropoff"]["recipient_phone"] == "+251911000002"
    assert body["dropoff"]["contact_name"] == "Hana Tesfaye"
    assert body["dropoff"]["contact_phone"] == "+251911000002"
    assert body["dropoff"]["latitude"] == pytest.approx(stored.dropoff.latitude)
    assert body["description"] == "Two books"
    assert body["declared_value_santim"] == 50_000
    assert body["prohibited_items_confirmed_at"] == WEDNESDAY_10_00.isoformat().replace(
        "+00:00", "Z"
    )
    assert body["history"] == [
        {
            "from_status": None,
            "to_status": "pending_payment",
            "actor_role": "customer",
            "reason": None,
            "created_at": body["history"][0]["created_at"],
        }
    ]

    parcel = await db_session.get(ParcelOrder, uuid.UUID(body["id"]))
    assert parcel is not None
    assert parcel.sender_user_id == sender.id
    assert parcel.recipient_user_id is None
    assert parcel.courier_earning_santim == stored.courier_earning_santim
    assert parcel.commission_santim == stored.commission_santim
    assert parcel.courier_earning_santim + parcel.commission_santim == parcel.total_santim
    assert parcel.pickup_code_hash is None and parcel.delivery_code_hash is None
    history = await db_session.scalar(
        select(ParcelStatusHistory).where(ParcelStatusHistory.parcel_id == parcel.id)
    )
    assert history is not None
    assert (history.actor_role, history.actor_user_id) == (ActorRole.CUSTOMER, sender.id)
    # The quote is used up.
    assert await redis.get(f"{KEY_PREFIX}{quote['quote_id']}") is None


async def test_recipient_phone_in_national_format_is_normalised(
    client: AsyncClient, headers: dict[str, str], user_factory: UserFactory
) -> None:
    recipient = await user_factory(role=UserRole.CUSTOMER)
    assert recipient.phone is not None
    body = create_body(await quote_id(client, headers))
    body["dropoff"]["recipient_phone"] = national(recipient.phone)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 201, response.text
    assert response.json()["dropoff"]["recipient_phone"] == recipient.phone


async def test_recipient_user_id_is_stored(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    recipient = await user_factory(role=UserRole.CUSTOMER)
    assert recipient.phone is not None
    body = create_body(await quote_id(client, headers))
    body["dropoff"]["recipient_phone"] = recipient.phone

    response = await create_parcel(client, headers, body)

    parcel = await db_session.get(ParcelOrder, uuid.UUID(response.json()["id"]))
    assert parcel is not None and parcel.recipient_user_id == recipient.id


async def test_separate_dropoff_contact_and_photos(
    client: AsyncClient, headers: dict[str, str], sender: User, db_session: AsyncSession
) -> None:
    photo = await confirmed_upload(db_session, sender, purpose=UploadPurpose.PARCEL_PHOTO)
    body = create_body(await quote_id(client, headers), photo_keys=[photo, photo])
    body["dropoff"].update(contact_name="Guard at the gate", contact_phone="+251711000003")

    response = await create_parcel(client, headers, body)

    assert response.status_code == 201, response.text
    out = response.json()
    assert out["dropoff"]["contact_name"] == "Guard at the gate"
    assert out["dropoff"]["contact_phone"] == "+251711000003"
    assert out["photo_keys"] == [photo]  # duplicates are dropped


async def test_declared_value_at_the_maximum_is_allowed(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = create_body(await quote_id(client, headers), declared_value_santim=500_000)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 201, response.text


# ---------------------------------------------------------------------------
# Idempotency and the quote


async def test_same_key_returns_the_first_response(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    body = create_body(await quote_id(client, headers))

    first = await create_parcel(client, headers, body, key="send-1")
    second = await create_parcel(client, headers, body, key="send-1")

    assert first.status_code == second.status_code == 201
    assert second.json() == first.json()
    assert await parcel_count(db_session) == 1


async def test_same_key_with_another_body_is_refused(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = create_body(await quote_id(client, headers))
    await create_parcel(client, headers, body, key="send-1")

    response = await create_parcel(
        client, headers, {**body, "description": "Three books"}, key="send-1"
    )

    assert response.status_code == 409
    assert error_code(response) == "IDEMPOTENCY_KEY_REUSED"


async def test_idempotency_key_is_required(client: AsyncClient, headers: dict[str, str]) -> None:
    body = create_body(await quote_id(client, headers))

    response = await client.post(PARCELS_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_a_quote_is_used_once(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    body = create_body(await quote_id(client, headers))
    await create_parcel(client, headers, body)

    response = await create_parcel(client, headers, body)  # a new key

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"
    assert await parcel_count(db_session) == 1


async def test_a_refused_request_keeps_the_quote(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    quote = await quote_id(client, headers)
    refused = await create_parcel(
        client, headers, create_body(quote, prohibited_items_confirmed=False)
    )
    assert refused.status_code == 422

    response = await create_parcel(client, headers, create_body(quote))

    assert response.status_code == 201, response.text


async def test_unknown_quote(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await create_parcel(client, headers, create_body(str(uuid.uuid4())))

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_expired_quote(client: AsyncClient, headers: dict[str, str], app: FastAPI) -> None:
    quote = await quote_id(client, headers)
    app.dependency_overrides[utc_now] = lambda: (
        WEDNESDAY_10_00 + timedelta(seconds=QUOTE_TTL_SECONDS)
    )

    response = await create_parcel(client, headers, create_body(quote))

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_another_senders_quote(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    quote = await quote_id(client, headers)
    other = await user_factory(role=UserRole.CUSTOMER)

    response = await create_parcel(client, auth_headers(other), create_body(quote))

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_settings_changed_since_the_quote(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession, redis: Redis
) -> None:
    quote = await quote_id(client, headers)
    await set_parcel_settings(db_session, courier_share_bps=7_000)
    await redis.delete("platform_settings:current")

    response = await create_parcel(client, headers, create_body(quote))

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


# ---------------------------------------------------------------------------
# Feature flag and phone


async def test_disabled_returns_403(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession, redis: Redis
) -> None:
    quote = await quote_id(client, headers)
    await set_parcel_settings(db_session, enabled=False)
    await redis.delete("platform_settings:current")

    response = await create_parcel(client, headers, create_body(quote))

    assert response.status_code == 403
    assert error_code(response) == "PARCELS_DISABLED"
    assert await parcel_count(db_session) == 0


async def test_requires_a_verified_phone(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER, phone=None, email="g@example.com")
    quote = await quote_id(client, auth_headers(user))

    response = await create_parcel(client, auth_headers(user), create_body(quote))

    assert response.status_code == 403
    assert error_code(response) == "PHONE_REQUIRED"


# ---------------------------------------------------------------------------
# Validation


@pytest.mark.parametrize(
    ("place", "field", "value"),
    [
        ("dropoff", "recipient_phone", "12345"),
        ("dropoff", "recipient_phone", "+254711000000"),  # Kenyan
        ("dropoff", "contact_phone", "0811000000"),
        ("pickup", "contact_phone", "not a phone"),
    ],
)
async def test_invalid_phone(
    client: AsyncClient, headers: dict[str, str], place: str, field: str, value: str
) -> None:
    body = create_body(await quote_id(client, headers))
    body[place][field] = value
    if field == "contact_phone" and place == "dropoff":
        body["dropoff"]["contact_name"] = "Guard"

    response = await create_parcel(client, headers, body)

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PHONE"
    assert response.json()["error"]["details"] == {"field": f"{place}.{field}"}


async def test_recipient_cannot_be_the_sender(
    client: AsyncClient, headers: dict[str, str], sender: User
) -> None:
    assert sender.phone is not None
    body = create_body(await quote_id(client, headers))
    body["dropoff"]["recipient_phone"] = national(sender.phone)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 422
    assert error_code(response) == "RECIPIENT_IS_SENDER"


async def test_declared_value_above_the_setting(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession, redis: Redis
) -> None:
    await set_parcel_settings(db_session, max_declared_value_santim=100_000)
    await redis.delete("platform_settings:current")
    body = create_body(await quote_id(client, headers), declared_value_santim=100_001)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 422
    assert error_code(response) == "DECLARED_VALUE_TOO_HIGH"
    assert response.json()["error"]["details"] == {
        "declared_value_santim": 100_001,
        "max_declared_value_santim": 100_000,
    }


async def test_prohibited_items_must_be_confirmed(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = create_body(await quote_id(client, headers), prohibited_items_confirmed=False)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 422
    assert error_code(response) == "PROHIBITED_ITEMS_NOT_CONFIRMED"


@pytest.mark.parametrize(
    "overrides",
    [
        {"description": "x" * 201},
        {"description": "   "},
        {"declared_value_santim": -1},
        {"photo_keys": ["a", "b", "c", "d"]},
        {"total_santim": 1},
        {"prohibited_items_confirmed": None},
    ],
)
async def test_validation_errors(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    body = create_body(await quote_id(client, headers), **overrides)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_description_of_200_characters_is_allowed(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = create_body(await quote_id(client, headers), description="x" * 200)

    response = await create_parcel(client, headers, body)

    assert response.status_code == 201, response.text


@pytest.mark.parametrize(
    ("purpose", "status", "code"),
    [
        (UploadPurpose.DELIVERY_ISSUE_PHOTO, UploadStatus.CONFIRMED, "UPLOAD_PURPOSE_MISMATCH"),
        (UploadPurpose.PARCEL_PHOTO, UploadStatus.PENDING, "UPLOAD_NOT_CONFIRMED"),
    ],
)
async def test_photo_must_be_a_confirmed_parcel_photo(
    client: AsyncClient,
    headers: dict[str, str],
    sender: User,
    db_session: AsyncSession,
    purpose: UploadPurpose,
    status: UploadStatus,
    code: str,
) -> None:
    photo = await confirmed_upload(db_session, sender, purpose=purpose, status=status)
    body = create_body(await quote_id(client, headers), photo_keys=[photo])

    response = await create_parcel(client, headers, body)

    assert error_code(response) == code


async def test_another_users_photo_is_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    other = await user_factory(role=UserRole.CUSTOMER)
    photo = await confirmed_upload(db_session, other, purpose=UploadPurpose.PARCEL_PHOTO)
    body = create_body(await quote_id(client, headers), photo_keys=[photo])

    response = await create_parcel(client, headers, body)

    assert response.status_code == 404
    assert error_code(response) == "UPLOAD_NOT_FOUND"


# ---------------------------------------------------------------------------
# Auth


async def test_requires_authentication(client: AsyncClient) -> None:
    response = await create_parcel(client, {}, create_body(str(uuid.uuid4())))

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_customers_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await create_parcel(client, auth_headers(user), create_body(str(uuid.uuid4())))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_parcel_status_is_pending_payment(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await create_parcel(client, headers, create_body(await quote_id(client, headers)))

    parcel = await db_session.scalar(select(ParcelOrder))

    assert parcel is not None and parcel.status is ParcelStatus.PENDING_PAYMENT
