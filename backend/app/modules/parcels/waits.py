"""The courier's waits at the pickup point, the drop-off and back at the sender.

A wait starts when the courier reports arriving and ends at the parcel's
next status change (picked up, refused, delivered, returned, cancelled,
failed, reassigned). Minutes beyond the parcel's ``free_wait_min`` are
recorded with what they would cost at ``wait_fee_per_min_santim`` (the
settings version the parcel was priced with). Admins see them; nothing is
charged in the MVP.
"""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.parcels import repository
from app.modules.parcels.models import ParcelOrder, ParcelWait, WaitStop
from app.modules.platform_settings.service import parcel_settings_of_version

SECONDS_PER_MINUTE = 60


async def start(
    session: AsyncSession, parcel: ParcelOrder, courier_id: object, stop: WaitStop, now: datetime
) -> None:
    """The courier arrived at ``stop``: any earlier open wait ends, a new one starts."""
    await end_open(session, parcel, now)
    await repository.add_wait(
        session, ParcelWait(parcel_id=parcel.id, courier_id=courier_id, stop=stop, arrived_at=now)
    )


async def end_open(session: AsyncSession, parcel: ParcelOrder, now: datetime) -> ParcelWait | None:
    """End the parcel's open wait, if any, and record its extra minutes and fee."""
    wait = await repository.open_wait(session, parcel.id)
    if wait is None:
        return None
    settings = await parcel_settings_of_version(session, parcel.settings_version)
    waited_min = max(int((now - wait.arrived_at).total_seconds()) // SECONDS_PER_MINUTE, 0)
    wait.ended_at = max(now, wait.arrived_at)
    wait.extra_min = max(waited_min - settings.free_wait_min, 0)
    wait.wait_fee_santim = wait.extra_min * settings.wait_fee_per_min_santim
    await repository.save(session)
    return wait
