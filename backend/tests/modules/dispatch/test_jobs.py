"""The kind-independent dispatch core (``app.modules.dispatch.jobs``).

The engine, offers, the accept race and reassignment are covered for orders
by the other tests of this package, which run unchanged through
``jobs.Dispatcher`` and ``order_jobs.OrderJobs``.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import VehicleType
from app.modules.dispatch import jobs, start
from app.modules.dispatch.models import DeliveryOffer, JobKind
from app.modules.dispatch.order_jobs import ORDER_JOBS
from app.modules.dispatch.service import DISPATCHER
from app.modules.orders import event_types
from app.modules.payments import queue


def test_revoke_reasons_are_the_order_event_reasons() -> None:
    assert jobs.REVOKED_EXPIRED == event_types.REVOKED_EXPIRED
    assert jobs.REVOKED_WITHDRAWN == event_types.REVOKED_WITHDRAWN


def test_a_dispatcher_needs_a_source() -> None:
    with pytest.raises(ValueError):
        jobs.Dispatcher([])


def test_the_dispatcher_finds_the_source_of_an_order_offer() -> None:
    offer = DeliveryOffer(order_id=uuid.uuid4(), courier_id=uuid.uuid4())
    assert DISPATCHER.source_of_offer(offer) is ORDER_JOBS
    assert DISPATCHER.job_id_of_offer(offer) == offer.order_id


def test_an_offer_without_a_job_is_an_error() -> None:
    with pytest.raises(RuntimeError):
        DISPATCHER.source_of_offer(DeliveryOffer(courier_id=uuid.uuid4()))


@pytest.mark.parametrize(("kind", "extra"), [(JobKind.ORDER, ()), (JobKind.PARCEL, ("parcel",))])
def test_the_advance_task_gets_the_kind_unless_it_is_an_order(
    monkeypatch: pytest.MonkeyPatch, kind: JobKind, extra: tuple[str, ...]
) -> None:
    queued: list[tuple[str, tuple[Any, ...], float | None]] = []

    def record(_: AsyncSession, name: str, *args: Any, countdown: float | None = None) -> None:
        queued.append((name, args, countdown))

    monkeypatch.setattr(queue, "after_commit", record)
    job_id = uuid.uuid4()
    start.queue_advance(AsyncSession(), job_id, countdown=5, kind=kind)
    assert queued == [(start.ADVANCE_TASK, (str(job_id), *extra), 5)]


def test_a_job_with_vehicle_types_only_matches_those_vehicles() -> None:
    now = datetime.now(UTC)
    any_vehicle = DISPATCHER.dispatchable(now)
    two_wheels = DISPATCHER.dispatchable(
        now, frozenset({VehicleType.BICYCLE, VehicleType.MOTORBIKE})
    )
    assert len(two_wheels) == len(any_vehicle) + 1
    compiled = str(two_wheels[-1].compile(compile_kwargs={"literal_binds": True}))
    assert "vehicle_type IN ('bicycle', 'motorbike')" in compiled
