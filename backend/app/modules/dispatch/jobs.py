"""Courier jobs: the part of dispatch that is the same for every kind of delivery.

A courier job (``CourierJob``) is something one courier carries from a pickup
point to a drop-off point for an earning. Each kind (``JobKind``: an order, a
parcel) plugs in a ``JobSource``: how to lock its row, whether it still needs
a courier, how to assign one and which outbox events to write. The
``Dispatcher`` holds every source and does the rest the same way for all.

**The engine** (``Dispatcher.advance``) runs for one job with its row locked,
so one run at a time works on it. It is queued when the search starts
(``dispatch.start``), when an offer is declined, when an offer's time is up,
and by the beat sweep for every job still searching. Each run:

1. stops if the job no longer needs a courier (assigned, final, or not
   ready to search), withdrawing any open offer;
2. flags the job for an admin once the search has run for
   ``ATTENTION_AFTER`` (15 min); it is never cancelled automatically and
   the search goes on;
3. waits while the current offer is open and not timed out; expires it
   once it is;
4. runs the next round when due: right after an offer ended, or
   ``RETRY_INTERVAL`` after a round that found nobody. Rounds 1 to
   ``NARROW_ROUNDS`` search ``RADIUS_M``, later rounds ``WIDE_RADIUS_M``. A
   round takes the couriers in the GEO set within the radius of the pickup
   point, nearest first, confirms each in the database (approved, online,
   fresh location, a vehicle the job allows, no active job of any kind, no
   open offer, never offered this job), locks the first that still
   qualifies (``SKIP LOCKED``) and offers it the job for
   ``courier_offer_timeout_sec``.

**Accepting** locks the job, then the courier, then the offer. The offer
must still be open and in time (409 ``OFFER_EXPIRED``) and the job still
without a courier (409 ``ALREADY_ASSIGNED``): of two couriers accepting the
same job, exactly one wins.

Lock order everywhere: job, courier, offer.
"""

import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, ClassVar, Final

import structlog
from sqlalchemy import ColumnElement, exists, or_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import InstrumentedAttribute

from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.couriers.models import Courier, CourierStatus, VehicleType
from app.modules.dispatch import repository, start
from app.modules.dispatch.errors import (
    AlreadyAssigned,
    CourierBusy,
    CourierNotAvailable,
    OfferExpired,
    OfferNotFound,
)
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, JobKind, OfferStatus
from app.modules.orders.state_machine import Actor
from app.modules.platform_settings import repository as settings_repository
from app.modules.platform_settings.models import DEFAULT_VALUES

logger = structlog.get_logger(__name__)

STALE_AFTER: Final = timedelta(minutes=2)
RADIUS_M: Final = 5_000
WIDE_RADIUS_M: Final = 8_000
NARROW_ROUNDS: Final = 3
ATTENTION_AFTER: Final = timedelta(minutes=15)
RETRY_INTERVAL: Final = timedelta(seconds=30)
# GEO hits looked at per round, nearest first.
CANDIDATE_LIMIT: Final = 50
# The offer's own timer fires a little after expires_at, so the run sees it expired.
OFFER_TIMER_SLACK_SECONDS: Final = 1
SWEEP_BATCH: Final = 500
_DEFAULT_OFFER_TIMEOUT_SEC: Final = int(str(DEFAULT_VALUES["courier_offer_timeout_sec"]))

# Why an offer ended without an answer (``JobEvent.OFFER_REVOKED`` meta ``reason``).
REVOKED_EXPIRED: Final = "expired"
REVOKED_WITHDRAWN: Final = "withdrawn"


@dataclass(frozen=True)
class GeoPoint:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class CourierJob:
    """What dispatch needs to know about a job to find it a courier."""

    id: uuid.UUID
    kind: JobKind
    pickup: GeoPoint
    dropoff: GeoPoint
    # The vehicles that may carry it; None: any.
    vehicle_types: frozenset[VehicleType] | None
    earning_santim: int


class JobEvent(StrEnum):
    """What dispatch tells a source to publish; each source names its own outbox event."""

    OFFERED = "offered"
    OFFER_REVOKED = "offer_revoked"
    ASSIGNED = "assigned"
    RESTARTED = "restarted"


class JobSource[R](ABC):
    """One kind of courier job, seen from dispatch. ``R`` is its row (e.g. ``Order``)."""

    kind: ClassVar[JobKind]

    def __init__(
        self, offer_column: InstrumentedAttribute[Any], job_column: InstrumentedAttribute[Any]
    ) -> None:
        # The columns of delivery_offers and dispatch_jobs that name a job of this kind.
        # Instance attributes: on the class they would act as descriptors.
        self.offer_column = offer_column
        self.job_column = job_column

    @abstractmethod
    async def lock(self, session: AsyncSession, job_id: uuid.UUID) -> R | None:
        """The row, locked (``SELECT ... FOR UPDATE``) and fresh."""

    @abstractmethod
    def id_of(self, row: R) -> uuid.UUID: ...

    @abstractmethod
    def courier_of(self, row: R) -> uuid.UUID | None: ...

    @abstractmethod
    def is_searching(self, row: R) -> bool:
        """The job still needs a courier and may be offered."""

    @abstractmethod
    def still_searching(self) -> ColumnElement[bool]:
        """``is_searching`` in SQL, for the job of a ``delivery_offers`` row (correlated)."""

    @abstractmethod
    async def searching_ids(self, session: AsyncSession, limit: int) -> list[uuid.UUID]: ...

    @abstractmethod
    def busy(self, courier_id: uuid.UUID | InstrumentedAttribute[uuid.UUID]) -> ColumnElement[bool]:
        """The courier carries an unfinished job of this kind."""

    @abstractmethod
    async def active_job_id(
        self, session: AsyncSession, courier_id: uuid.UUID
    ) -> uuid.UUID | None: ...

    @abstractmethod
    async def describe(self, session: AsyncSession, row: R) -> CourierJob: ...

    @abstractmethod
    def needs_attention(self, row: R) -> bool: ...

    @abstractmethod
    async def flag_no_courier(
        self, session: AsyncSession, row: R, now: datetime, meta: dict[str, Any]
    ) -> None:
        """Flag the locked row for an admin: nobody took it in ``ATTENTION_AFTER``."""

    @abstractmethod
    async def record(
        self,
        session: AsyncSession,
        row: R,
        event: JobEvent,
        actor: Actor,
        meta: dict[str, Any],
    ) -> None: ...

    @abstractmethod
    async def assign(
        self,
        session: AsyncSession,
        row: R,
        courier_id: uuid.UUID,
        actor: Actor,
        *,
        clear_attention: bool = False,
    ) -> R:
        """Give the locked row to the courier (``actor`` moves its status if that changes)."""

    @abstractmethod
    async def unassign(self, session: AsyncSession, row: R, actor: Actor) -> R:
        """Take the locked row from its courier, search again, clear its flag."""


class Outcome(StrEnum):
    # The job no longer needs a courier.
    STOPPED = "stopped"
    # An offer is open and in time.
    WAITING = "waiting"
    # The last round found nobody and the next is not due yet.
    NOT_DUE = "not_due"
    OFFERED = "offered"
    NO_COURIER = "no_courier"


@dataclass(frozen=True)
class AdvanceResult:
    outcome: Outcome
    offer: DeliveryOffer | None = None


def is_fresh(courier: Courier, now: datetime) -> bool:
    return courier.last_location_at is not None and courier.last_location_at >= now - STALE_AFTER


async def offer_timeout_sec(session: AsyncSession) -> int:
    row = await settings_repository.get_latest(session)
    if row is None:
        logger.warning("dispatch.offer_timeout_default_used")
        return _DEFAULT_OFFER_TIMEOUT_SEC
    return row.courier_offer_timeout_sec


def _busy_details(kind: JobKind, job_id: uuid.UUID) -> dict[str, str]:
    return {f"{kind.value}_id": str(job_id)}


class Dispatcher:
    """Finds couriers for every kind of job; one ``JobSource`` per kind."""

    def __init__(self, sources: Sequence[JobSource[Any]]) -> None:
        if not sources:
            raise ValueError("a dispatcher needs at least one job source")
        self._sources: dict[JobKind, JobSource[Any]] = {s.kind: s for s in sources}

    def source(self, kind: JobKind) -> JobSource[Any]:
        return self._sources[kind]

    def source_of_offer(self, offer: DeliveryOffer) -> JobSource[Any]:
        for source in self._sources.values():
            if getattr(offer, source.offer_column.key) is not None:
                return source
        raise RuntimeError(f"offer {offer.id} names no job")

    def job_id_of_offer(self, offer: DeliveryOffer) -> uuid.UUID:
        job_id: uuid.UUID = getattr(offer, self.source_of_offer(offer).offer_column.key)
        return job_id

    # -----------------------------------------------------------------------
    # Conditions shared by every kind

    def live_offer(self, now: datetime) -> ColumnElement[bool]:
        """An offer that can still be accepted: open, in time, its job still searching."""
        wanted = or_(*(s.still_searching() for s in self._sources.values()))
        return repository.live_offer(now, wanted)

    def busy(self, courier_id: uuid.UUID | InstrumentedAttribute[uuid.UUID]) -> ColumnElement[bool]:
        """The courier carries an unfinished job of any kind."""
        return or_(*(s.busy(courier_id) for s in self._sources.values()))

    async def active_job(
        self, session: AsyncSession, courier_id: uuid.UUID
    ) -> tuple[JobKind, uuid.UUID] | None:
        """The courier's unfinished job, if any."""
        for source in self._sources.values():
            job_id = await source.active_job_id(session, courier_id)
            if job_id is not None:
                return source.kind, job_id
        return None

    def dispatchable(
        self, now: datetime, vehicle_types: frozenset[VehicleType] | None = None
    ) -> list[ColumnElement[bool]]:
        """Approved, online, a fresh location, an allowed vehicle, free, no open offer."""
        conditions = [
            Courier.status == CourierStatus.APPROVED,
            Courier.is_online.is_(True),
            Courier.last_location_at >= now - STALE_AFTER,
            ~self.busy(Courier.id),
            ~exists().where(DeliveryOffer.courier_id == Courier.id, self.live_offer(now)),
        ]
        if vehicle_types is not None:
            conditions.append(Courier.vehicle_type.in_(sorted(vehicle_types)))
        return conditions

    # -----------------------------------------------------------------------
    # Starting a search

    def queue_advance(
        self,
        session: AsyncSession,
        kind: JobKind,
        job_id: uuid.UUID,
        countdown: float | None = None,
    ) -> None:
        start.queue_advance(session, job_id, countdown=countdown, kind=kind)

    async def restart(
        self, session: AsyncSession, source: JobSource[Any], job_id: uuid.UUID, now: datetime
    ) -> None:
        """(Re)start the job's search; its first round runs once ``session`` commits."""
        await repository.reset_job(session, source.job_column, job_id, now)
        self.queue_advance(session, source.kind, job_id)

    async def _revoked(
        self,
        session: AsyncSession,
        source: JobSource[Any],
        row: Any,
        offers: Sequence[tuple[uuid.UUID, uuid.UUID]],
        reason: str,
        actor: Actor,
    ) -> None:
        for offer_id, courier_id in offers:
            await source.record(
                session,
                row,
                JobEvent.OFFER_REVOKED,
                actor,
                {
                    "offer_id": str(offer_id),
                    "offered_courier_id": str(courier_id),
                    "reason": reason,
                },
            )

    async def withdraw(
        self, session: AsyncSession, source: JobSource[Any], row: Any, actor: Actor
    ) -> None:
        """Withdraw the job's open offers (it was cancelled, failed or reassigned)."""
        job_id = source.id_of(row)
        withdrawn = await repository.withdraw_offers(session, source.offer_column, job_id)
        await self._revoked(session, source, row, withdrawn, REVOKED_WITHDRAWN, actor)

    # -----------------------------------------------------------------------
    # Offers (courier)

    async def live_offer_of_courier(
        self, session: AsyncSession, courier_id: uuid.UUID, now: datetime
    ) -> DeliveryOffer | None:
        return await repository.live_offer_of_courier(session, courier_id, self.live_offer(now))

    async def accept(
        self,
        session: AsyncSession,
        courier_id: uuid.UUID,
        offer_id: uuid.UUID,
        accepted_by: Actor,
        now: datetime,
        kind: JobKind,
    ) -> tuple[JobSource[Any], Any]:
        """The courier takes the offered job; returns its source and the assigned row.

        Only an offer of ``kind`` (each kind has its own endpoint): 404 otherwise.
        """
        found = await repository.get_offer(session, offer_id)
        if (
            found is None
            or found.courier_id != courier_id
            or self.source_of_offer(found).kind != kind
        ):
            raise OfferNotFound(details={"offer_id": str(offer_id)})
        source = self.source_of_offer(found)

        row = await source.lock(session, self.job_id_of_offer(found))
        courier = await couriers_repository.get(session, courier_id, for_update=True)
        offer = await repository.lock_offer(session, offer_id)
        if row is None or courier is None or offer is None:  # never deleted
            raise OfferNotFound(details={"offer_id": str(offer_id)})
        if offer.status != OfferStatus.OFFERED or offer.expires_at <= now:
            raise OfferExpired(details={"offer_id": str(offer.id), "status": offer.status.value})
        if source.courier_of(row) is not None:
            raise AlreadyAssigned(details=_busy_details(source.kind, source.id_of(row)))
        if not source.is_searching(row):
            raise OfferExpired(details={"offer_id": str(offer.id), "status": offer.status.value})
        if courier.status != CourierStatus.APPROVED or not courier.is_online:
            raise CourierNotAvailable(
                details={"status": courier.status.value, "is_online": courier.is_online}
            )
        active = await self.active_job(session, courier.id)
        if active is not None:
            raise CourierBusy(details=_busy_details(*active))

        offer.status = OfferStatus.ACCEPTED
        offer.responded_at = now
        row = await source.assign(session, row, courier.id, Actor.system())
        await couriers_repository.adjust_order_count(session, courier.id, +1)
        meta = {"offer_id": str(offer.id)}
        await source.record(session, row, JobEvent.ASSIGNED, accepted_by, meta)
        return source, row

    async def decline(
        self,
        session: AsyncSession,
        courier_id: uuid.UUID,
        offer_id: uuid.UUID,
        reason: str | None,
        now: datetime,
        kind: JobKind,
    ) -> DeliveryOffer:
        """Decline the open offer of ``kind``; the job moves on to the next courier after commit."""
        offer = await repository.lock_offer(session, offer_id)
        if (
            offer is None
            or offer.courier_id != courier_id
            or self.source_of_offer(offer).kind != kind
        ):
            raise OfferNotFound(details={"offer_id": str(offer_id)})
        if offer.status != OfferStatus.OFFERED or offer.expires_at <= now:
            raise OfferExpired(details={"offer_id": str(offer.id), "status": offer.status.value})
        offer.status = OfferStatus.DECLINED
        offer.responded_at = now
        offer.decline_reason = reason
        await session.flush()
        self.queue_advance(session, self.source_of_offer(offer).kind, self.job_id_of_offer(offer))
        return offer

    async def decline_all_of_courier(
        self, session: AsyncSession, courier_id: uuid.UUID, reason: str, now: datetime
    ) -> None:
        """Decline every open offer of the (locked) courier, e.g. as it goes offline."""
        for offer in await repository.lock_open_offers_of_courier(session, courier_id):
            offer.status = OfferStatus.DECLINED
            offer.responded_at = now
            offer.decline_reason = reason
            self.queue_advance(
                session, self.source_of_offer(offer).kind, self.job_id_of_offer(offer)
            )

    # -----------------------------------------------------------------------
    # The engine

    async def _flag_if_overdue(
        self,
        session: AsyncSession,
        source: JobSource[Any],
        row: Any,
        job: DispatchJob,
        now: datetime,
    ) -> None:
        if source.needs_attention(row) or now - job.started_at < ATTENTION_AFTER:
            return
        await source.flag_no_courier(session, row, now, {"rounds": job.rounds})
        logger.warning(
            "dispatch.no_courier_found",
            kind=source.kind.value,
            job_id=str(source.id_of(row)),
            rounds=job.rounds,
        )

    async def _run_round(
        self,
        session: AsyncSession,
        geo: CourierGeo,
        source: JobSource[Any],
        row: Any,
        job: DispatchJob,
        now: datetime,
    ) -> DeliveryOffer | None:
        job.rounds += 1
        job.last_round_at = now
        job.current_offer_id = None
        radius = RADIUS_M if job.rounds <= NARROW_ROUNDS else WIDE_RADIUS_M
        courier_job = await source.describe(session, row)

        hits = await geo.nearby(
            courier_job.pickup.latitude, courier_job.pickup.longitude, radius, CANDIDATE_LIMIT
        )
        ids = [hit.courier_id for hit in hits]
        offline = await repository.offline_ids(session, ids)
        await geo.remove(*offline)
        asked = await repository.offered_courier_ids(session, source.offer_column, courier_job.id)
        conditions = self.dispatchable(now, courier_job.vehicle_types)
        candidates = await repository.dispatchable_ids(
            session, [i for i in ids if i not in offline and i not in asked], conditions
        )

        offer = None
        timeout = await offer_timeout_sec(session)
        for hit in hits:
            if hit.courier_id not in candidates:
                continue
            courier = await repository.lock_if_dispatchable(session, hit.courier_id, conditions)
            if courier is None:
                continue
            await repository.expire_dead_offers_of_courier(
                session, courier.id, self.live_offer(now)
            )
            offer = await repository.add_offer(
                session,
                DeliveryOffer(
                    **{source.offer_column.key: courier_job.id},
                    courier_id=courier.id,
                    round=job.rounds,
                    radius_m=radius,
                    distance_m=round(hit.distance_m),
                    expires_at=now + timedelta(seconds=timeout),
                ),
            )
            if offer is not None:
                break

        if offer is not None:
            job.current_offer_id = offer.id
        await session.flush()
        if offer is None:
            logger.info(
                "dispatch.round_empty",
                kind=source.kind.value,
                job_id=str(courier_job.id),
                round=job.rounds,
                radius_m=radius,
            )
            return None
        self.queue_advance(
            session, source.kind, courier_job.id, countdown=timeout + OFFER_TIMER_SLACK_SECONDS
        )
        await source.record(
            session,
            row,
            JobEvent.OFFERED,
            Actor.system(),
            {
                "offer_id": str(offer.id),
                "offered_courier_id": str(offer.courier_id),
                "expires_at": offer.expires_at.isoformat(),
                "round": offer.round,
            },
        )
        return offer

    async def advance(
        self,
        session: AsyncSession,
        geo: CourierGeo,
        kind: JobKind,
        job_id: uuid.UUID,
        now: datetime,
    ) -> AdvanceResult:
        """One engine run for the job in the caller's transaction (the caller commits)."""
        source = self.source(kind)
        row = await source.lock(session, job_id)
        if row is None:
            return AdvanceResult(Outcome.STOPPED)
        if not source.is_searching(row):
            await self.withdraw(session, source, row, Actor.system())
            return AdvanceResult(Outcome.STOPPED)

        job = await repository.get_job(session, source.job_column, job_id)
        if job is None:  # searching jobs always have one; repair rather than stall
            await repository.reset_job(session, source.job_column, job_id, now)
            job = await repository.get_job(session, source.job_column, job_id)
            if job is None:
                raise RuntimeError("dispatch job was not created")
        await self._flag_if_overdue(session, source, row, job, now)

        if job.current_offer_id is not None:
            current = await repository.lock_offer(session, job.current_offer_id)
            if current is not None and current.status == OfferStatus.OFFERED:
                if current.expires_at > now:
                    return AdvanceResult(Outcome.WAITING, current)
                current.status = OfferStatus.EXPIRED
                await self._revoked(
                    session,
                    source,
                    row,
                    [(current.id, current.courier_id)],
                    REVOKED_EXPIRED,
                    Actor.system(),
                )
        elif job.last_round_at is not None and now < job.last_round_at + RETRY_INTERVAL:
            return AdvanceResult(Outcome.NOT_DUE)

        offer = await self._run_round(session, geo, source, row, job, now)
        return AdvanceResult(Outcome.OFFERED, offer) if offer else AdvanceResult(Outcome.NO_COURIER)

    async def run_advance(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        geo: CourierGeo,
        kind: JobKind,
        job_id: uuid.UUID,
        now: datetime,
    ) -> AdvanceResult:
        """``advance`` in its own committed transaction (the Celery task)."""
        async with sessionmaker() as session:
            result = await self.advance(session, geo, kind, job_id, now)
            await session.commit()
        return result

    async def sweep(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        geo: CourierGeo,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> int:
        """Run the engine for every job still searching; one transaction each. Returns the count.

        Catches timers and decline follow-ups that were lost, and paces the
        retries after empty rounds. One job failing does not stop the others.
        """
        done = 0
        for source in self._sources.values():
            async with sessionmaker() as session:
                job_ids = await source.searching_ids(session, SWEEP_BATCH)
            for job_id in job_ids:
                try:
                    await self.run_advance(sessionmaker, geo, source.kind, job_id, clock())
                except Exception:
                    logger.exception(
                        "dispatch.sweep_job_failed", kind=source.kind.value, job_id=str(job_id)
                    )
                    continue
                done += 1
        return done

    async def sweep_expired_offers(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        geo: CourierGeo,
        now: datetime,
    ) -> int:
        """Expire offers still ``offered`` past ``expires_at`` and move dispatch on.

        Catches offer timers that were lost. Per job, in one transaction with
        the job locked: an engine run (which expires the current offer and asks
        the next courier, or stops if the job no longer searches), then any
        other stale ``offered`` row of the job is expired. Returns the offers expired.
        """
        expired = errors = jobs = 0
        for source in self._sources.values():
            async with sessionmaker() as session:
                job_ids = await repository.jobs_with_expired_offers(
                    session, source.offer_column, now, SWEEP_BATCH
                )
            jobs += len(job_ids)
            for job_id in job_ids:
                try:
                    async with sessionmaker() as session:
                        before = await repository.expired_offer_count(
                            session, source.offer_column, job_id, now
                        )
                        await self.advance(session, geo, source.kind, job_id, now)
                        row = await source.lock(session, job_id)
                        leftovers = await repository.expire_offers_of_job(
                            session, source.offer_column, job_id, now
                        )
                        if row is not None and leftovers:
                            await self._revoked(
                                session, source, row, leftovers, REVOKED_EXPIRED, Actor.system()
                            )
                        await session.commit()
                    expired += before
                except Exception:
                    errors += 1
                    logger.exception(
                        "dispatch.sweep_expired_offer_failed",
                        kind=source.kind.value,
                        job_id=str(job_id),
                    )
        logger.info("dispatch.sweep_expired_offers", jobs=jobs, expired=expired, errors=errors)
        return expired

    # -----------------------------------------------------------------------
    # Admin reassignment

    async def reassign(
        self,
        session: AsyncSession,
        source: JobSource[Any],
        row: Any,
        courier_id: uuid.UUID | None,
        actor: Actor,
        now: datetime,
    ) -> Any:
        """Give the locked row to ``courier_id``, or take it from its courier and search again.

        The caller checks the row may still change courier. Open offers are
        withdrawn and the attention flag is cleared.
        """
        previous = source.courier_of(row)
        job_id = source.id_of(row)
        await self.withdraw(session, source, row, actor)

        if courier_id is None:
            row = await source.unassign(session, row, actor)
            if previous is not None:
                await couriers_repository.adjust_order_count(session, previous, -1)
            await self.restart(session, source, job_id, now)
            await source.record(
                session,
                row,
                JobEvent.RESTARTED,
                actor,
                {"previous_courier_id": str(previous) if previous else None},
            )
            return row

        courier = await couriers_repository.get(session, courier_id, for_update=True)
        if courier is None:
            raise CourierNotFound(details={"courier_id": str(courier_id)})
        if courier.status != CourierStatus.APPROVED or not courier.is_online:
            raise CourierNotAvailable(
                details={"status": courier.status.value, "is_online": courier.is_online}
            )
        active = await self.active_job(session, courier.id)
        if active is not None and active != (source.kind, job_id):
            raise CourierBusy(details=_busy_details(*active))
        allowed = (await source.describe(session, row)).vehicle_types
        if allowed is not None and courier.vehicle_type not in allowed:
            raise CourierNotAvailable(
                details={
                    "vehicle_type": courier.vehicle_type.value,
                    "allowed_vehicle_types": sorted(v.value for v in allowed),
                }
            )
        row = await source.assign(session, row, courier.id, actor, clear_attention=True)
        if previous != courier.id:
            if previous is not None:
                await couriers_repository.adjust_order_count(session, previous, -1)
            await couriers_repository.adjust_order_count(session, courier.id, +1)
        await source.record(
            session, row, JobEvent.ASSIGNED, actor, {"previous_courier_id": str(previous)}
        )
        return row
