"""The parcel state machine's table: who may make which move."""

import pytest

from app.modules.orders.models import ActorRole
from app.modules.parcels.models import ParcelStatus
from app.modules.parcels.repository import FINAL_STATUSES
from app.modules.parcels.state_machine import ALLOWED, allowed_next_statuses, is_allowed

S = ParcelStatus
R = ActorRole

HAPPY_PATH = [
    (S.PENDING_PAYMENT, S.SEARCHING_COURIER, R.SYSTEM),
    (S.SEARCHING_COURIER, S.COURIER_ASSIGNED, R.SYSTEM),
    (S.COURIER_ASSIGNED, S.COURIER_AT_PICKUP, R.COURIER),
    (S.COURIER_AT_PICKUP, S.PICKED_UP, R.COURIER),
    (S.PICKED_UP, S.ON_THE_WAY, R.COURIER),
    (S.ON_THE_WAY, S.AT_DROPOFF, R.COURIER),
    (S.AT_DROPOFF, S.DELIVERED, R.COURIER),
]


@pytest.mark.parametrize(("current", "target", "role"), HAPPY_PATH)
def test_the_happy_path(current: S, target: S, role: R) -> None:
    assert is_allowed(current, target, role)


@pytest.mark.parametrize("current", [s for s in S if s not in FINAL_STATUSES])
def test_an_admin_can_fail_any_parcel_in_progress(current: S) -> None:
    assert is_allowed(current, S.FAILED, R.ADMIN)
    assert not is_allowed(current, S.FAILED, R.COURIER)
    assert not is_allowed(current, S.FAILED, R.CUSTOMER)


@pytest.mark.parametrize("final", sorted(FINAL_STATUSES))
def test_final_statuses_have_no_moves(final: S) -> None:
    assert final not in ALLOWED
    assert all(allowed_next_statuses(final, role) == [] for role in R)


def test_the_sender_cancels_only_before_pickup() -> None:
    cancellable = {s for s in S if is_allowed(s, S.CANCELLED, R.CUSTOMER)}

    assert cancellable == {
        S.PENDING_PAYMENT,
        S.SEARCHING_COURIER,
        S.COURIER_ASSIGNED,
        S.COURIER_AT_PICKUP,
    }


def test_refusal_is_the_couriers_at_the_pickup_point_only() -> None:
    assert {s for s in S if is_allowed(s, S.REFUSED_AT_PICKUP, R.COURIER)} == {S.COURIER_AT_PICKUP}


def test_return_is_an_admin_move_while_carrying_then_the_courier_finishes() -> None:
    assert {s for s in S if is_allowed(s, S.RETURNING, R.ADMIN)} == {
        S.PICKED_UP,
        S.ON_THE_WAY,
        S.AT_DROPOFF,
    }
    assert allowed_next_statuses(S.RETURNING, R.COURIER) == [S.RETURNED]
    assert not any(is_allowed(s, S.RETURNING, R.COURIER) for s in S)


def test_only_the_system_confirms_payment() -> None:
    assert [r for r in R if is_allowed(S.PENDING_PAYMENT, S.SEARCHING_COURIER, r)] == [R.SYSTEM]
