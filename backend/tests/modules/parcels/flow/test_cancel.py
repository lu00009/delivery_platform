"""The sender's cancel: free before a courier, a fee for the courier after, none once picked up."""

from collections.abc import Callable

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger.service import courier_account
from app.modules.parcels.models import ParcelStatus
from app.modules.payments.models import PaymentStatus
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.parcels.flow.helpers import (
    CANCELLATION_FEE,
    Assigned,
    cancel_url,
    courier_url,
    current_payment,
    fresh_parcel,
    initiate,
    ledger_of,
    new_parcel,
    paid_parcel,
    picked_up,
    refunds_of,
)
from tests.modules.parcels.helpers import error_code

Headers = Callable[[User], dict[str, str]]
S = ParcelStatus


async def test_cancel_while_unpaid_is_free_and_closes_the_payment(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    parcel_id = await new_parcel(client, headers)
    assert (await initiate(client, headers, parcel_id)).status_code == 200

    response = await client.post(
        cancel_url(parcel_id), json={"reason": "Changed my mind"}, headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "cancelled"
    assert response.json()["cancellation_fee_santim"] is None
    assert (await current_payment(db_session, parcel_id)).status == PaymentStatus.CANCELLED
    assert await refunds_of(db_session, parcel_id) == []
    assert await ledger_of(db_session, parcel_id) == {}


async def test_cancel_while_searching_refunds_in_full(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str], fake: FakeProvider
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)

    response = await client.post(cancel_url(parcel_id), json={}, headers=headers)

    assert response.status_code == 200, response.text
    parcel = await fresh_parcel(db_session, parcel_id)
    assert parcel.status == S.CANCELLED
    (refund,) = await refunds_of(db_session, parcel_id)
    assert refund.amount_santim == parcel.total_santim
    assert await ledger_of(db_session, parcel_id) == {}  # in and straight back out


async def test_cancel_after_assignment_pays_the_courier_the_fee(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str], assigned: Assigned
) -> None:
    a = assigned
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)

    response = await client.post(cancel_url(a.parcel_id), json={}, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["cancellation_fee_santim"] == CANCELLATION_FEE
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert parcel.status == S.CANCELLED
    (refund,) = await refunds_of(db_session, a.parcel_id)
    assert refund.amount_santim == parcel.total_santim - CANCELLATION_FEE
    assert await ledger_of(db_session, a.parcel_id) == {
        "payment_gateway": -CANCELLATION_FEE,
        courier_account(a.rider.courier.id): CANCELLATION_FEE,
    }
    await db_session.refresh(a.rider.courier)
    assert a.rider.courier.current_order_count == 0
    # The courier's trip is over.
    step = await client.post(courier_url(a.parcel_id, "picked-up"), headers=a.headers)
    assert step.status_code in (404, 409, 422)


async def test_no_cancel_once_picked_up(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str], assigned: Assigned
) -> None:
    await picked_up(client, db_session, assigned)

    response = await client.post(cancel_url(assigned.parcel_id), json={}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "PARCEL_NOT_CANCELLABLE"
    assert (await fresh_parcel(db_session, assigned.parcel_id)).status == S.ON_THE_WAY


async def test_cancel_checks_auth_role_ownership_and_input(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    parcel_id = await new_parcel(client, headers)
    url = cancel_url(parcel_id)

    anonymous = await client.post(url, json={})
    as_courier = await client.post(
        url, json={}, headers=auth_headers(await user_factory(role=UserRole.COURIER))
    )
    as_stranger = await client.post(
        url, json={}, headers=auth_headers(await user_factory(role=UserRole.CUSTOMER))
    )
    too_long = await client.post(url, json={"reason": "x" * 1000}, headers=headers)

    assert anonymous.status_code == 401
    assert as_courier.status_code == 403
    assert as_stranger.status_code == 404
    assert error_code(as_stranger) == "PARCEL_NOT_FOUND"
    assert too_long.status_code == 422
    assert (await fresh_parcel(db_session, parcel_id)).status == S.PENDING_PAYMENT
